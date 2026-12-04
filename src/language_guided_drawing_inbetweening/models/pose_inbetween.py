"""Stage one: start pose + end pose + motion plan -> the poses in between.

The model predicts a correction to the straight line between the two poses, so with no
training it is exactly linear interpolation and the first and last frame always equal the
inputs. The plan enters as one progress value per body region and frame (see
:func:`..plan.render_progress`): 0 while the region is still in its start pose, 1 once it
has reached its end pose. It says *when* each region moves; *what* the region does is read
from the two poses.

A small Transformer over the sixteen frames is enough: the output is 18 numbers per frame and
the dataset is a few hundred windows. It trains in about a minute on a laptop CPU.
"""

from __future__ import annotations

import numpy as np
import torch
from torch import nn

from ..data.pose import POSE_DIM
from ..plan import REGION_ORDER, WINDOW_FRAMES, MotionPlan, render_progress

NUM_REGIONS = len(REGION_ORDER)


def plan_progress(plan: MotionPlan | None) -> np.ndarray:
    """Progress grid ``(WINDOW_FRAMES, NUM_REGIONS)``; all zeros when there is no plan."""
    if plan is None or not plan.events:
        return np.zeros((WINDOW_FRAMES, NUM_REGIONS), dtype=np.float32)
    curves = render_progress(plan, WINDOW_FRAMES)
    return np.array([curves[region] for region in REGION_ORDER], dtype=np.float32).T


def linear_inbetween(start: np.ndarray, end: np.ndarray) -> np.ndarray:
    """The endpoints-only reference: every joint moves in a straight line at constant speed."""
    weights = np.linspace(0.0, 1.0, WINDOW_FRAMES, dtype=np.float32).reshape(-1, 1, 1)
    return start[None] + weights * (end - start)[None]


class PoseInbetweener(nn.Module):
    def __init__(self, width: int = 96, layers: int = 3, heads: int = 4, dropout: float = 0.0):
        super().__init__()
        self.embed = nn.Linear(2 * POSE_DIM + NUM_REGIONS + 1, width)
        self.position = nn.Parameter(torch.zeros(WINDOW_FRAMES, width))
        layer = nn.TransformerEncoderLayer(
            width, heads, dim_feedforward=2 * width, dropout=dropout, batch_first=True,
            norm_first=True,
        )  # fmt: skip
        self.encoder = nn.TransformerEncoder(layer, layers, enable_nested_tensor=False)
        self.head = nn.Linear(width, POSE_DIM)
        nn.init.zeros_(self.head.weight)  # start as plain linear interpolation
        nn.init.zeros_(self.head.bias)
        time = torch.linspace(0.0, 1.0, WINDOW_FRAMES)
        inside = torch.ones(WINDOW_FRAMES)
        inside[0] = inside[-1] = 0.0
        self.register_buffer("time", time, persistent=False)
        self.register_buffer("inside", inside, persistent=False)

    def forward(
        self, start: torch.Tensor, end: torch.Tensor, progress: torch.Tensor
    ) -> torch.Tensor:
        """``start``/``end``: ``(B, POSE_DIM)``; ``progress``: ``(B, T, NUM_REGIONS)``.

        Returns ``(B, T, POSE_DIM)`` whose first and last frames are exactly the inputs.
        """
        batch = start.shape[0]
        time = self.time.view(1, -1, 1).expand(batch, -1, -1)
        line = start[:, None] + time * (end - start)[:, None]
        tokens = torch.cat(
            [
                start[:, None].expand(-1, WINDOW_FRAMES, -1),
                end[:, None].expand(-1, WINDOW_FRAMES, -1),
                progress,
                time,
            ],
            dim=-1,
        )
        hidden = self.encoder(self.embed(tokens) + self.position)
        return line + self.head(hidden) * self.inside.view(1, -1, 1)

    @torch.no_grad()
    def generate(self, start: np.ndarray, end: np.ndarray, plan: MotionPlan | None) -> np.ndarray:
        """One window from numpy poses ``(J, 2)``; returns ``(T, J, 2)``."""
        self.eval()
        device = self.time.device
        to = lambda a: torch.from_numpy(np.ascontiguousarray(a, dtype=np.float32)).to(device)  # noqa: E731
        out = self(to(start.reshape(1, -1)), to(end.reshape(1, -1)), to(plan_progress(plan)[None]))
        return out[0].cpu().numpy().reshape(WINDOW_FRAMES, -1, 2)
