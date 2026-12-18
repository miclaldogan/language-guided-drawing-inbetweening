"""The surprise-input cases of ``checks/surprise.py`` against the API and the worker."""

from __future__ import annotations

import pytest
from checks import surprise
from fastapi.testclient import TestClient
from test_worker import queue  # noqa: F401

from cue_api import worker
from cue_api.main import create_app
from cue_api.media import LocalMediaStore

from helpers import sign_up


def test_odd_pictures(client, settings, queue):  # noqa: F811
    sign_up(client)
    store = LocalMediaStore(settings.media_root)
    problems = {}
    for case in surprise.PICTURES:
        status, code, asset = surprise.try_picture(client, case.make())
        if (status, code) != (case.status, case.code):
            problems[case.name] = (status, code)
        elif status == surprise.ACCEPTED:
            end = surprise.try_picture(client, surprise.save(surprise.figure(shift=60)),
                                       "end_drawing")[2]  # fmt: skip
            job = surprise.submit(client, asset, end)
            assert worker.run_once(queue, store, "w1")
            if problem := surprise.result_problem(client, job):
                problems[case.name] = problem
    assert not problems


@pytest.mark.parametrize("case", surprise.SENTENCES, ids=lambda c: c.name)
def test_odd_sentences(shared_client, case):
    status, actions, reason = surprise.try_sentence(shared_client, case.text)
    assert (actions, status) == (case.actions, 200 if case.actions else 422)
    assert actions or reason


@pytest.fixture(scope="module")
def shared_client(tmp_path_factory, admin_url, api_password):
    """One database for all sentences: they only read."""
    import psycopg
    from conftest import API_LOGIN, Database, migrate
    from psycopg.conninfo import make_conninfo

    from cue_api.config import Settings

    with psycopg.connect(admin_url, autocommit=True) as admin:
        admin.execute("DROP DATABASE IF EXISTS t_surprise")
        admin.execute("CREATE DATABASE t_surprise")
    database = Database(make_conninfo(admin_url, dbname="t_surprise"))
    migrate(database.su)
    folder = tmp_path_factory.mktemp("surprise")
    settings = Settings(
        _env_file=None,
        database_url=make_conninfo(
            admin_url, dbname="t_surprise", user=API_LOGIN, password=api_password
        ),
        media_root=folder / "media",
        mail_outbox=folder / "outbox",
        cookie_secure=False,
    )
    with TestClient(create_app(settings)) as client:
        sign_up(client)
        yield client
    database.su.close()


def test_visitors_behind_the_proxy_are_counted_one_by_one(settings):
    """Behind HTTPS every request comes from the proxy; one visitor must not lock out the rest."""
    app = create_app(settings.model_copy(update={"trust_proxy": True}))
    with TestClient(app) as client:
        body = {"email": "nobody@example.test"}

        def ask(address):
            return client.post(
                "/api/auth/password/forgot", json=body, headers={"X-Forwarded-For": address}
            ).status_code

        first = [ask("203.0.113.1") for _ in range(61)]
        assert first[59] < 300 and first[60] == 429
        assert ask("203.0.113.2") < 300
        assert ask("203.0.113.1, 203.0.113.2") < 300  # a forged earlier entry changes nothing
