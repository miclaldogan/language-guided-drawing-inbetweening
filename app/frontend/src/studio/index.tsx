import { lazy, Suspense } from "react"
import { Navigate, Outlet, Route, Routes } from "react-router-dom"
import "./base.css"
import "./studio.css"
import { Account } from "./account"
import { ReauthHost } from "./account/reauth"
import { Enter, FinishSignUp, Forgot, Reset, TwoStep, VerifyEmail } from "./auth"
import { Credits } from "./billing"
import { Create } from "./create"
import { Drawings, Trash } from "./drawings"
import { Help, Privacy, Terms } from "./pages"
import { JobPage } from "./job"
import { Animations, Overview } from "./library"
import { RequireUser, SessionHost, useSession } from "./session"
import { Shell } from "./shell"
import { StylizePage } from "./stylize"
import { Closed } from "./showcase"
import { SHOWCASE } from "../lib/site"
import { ToastHost } from "./ui"

const DrawStudio = lazy(() => import("./draw"))

function NewAnimation() {
  return <Create owner={useSession().user!.id} />
}

export default function Studio() {
  return (
    <div className="studio">
      <ToastHost>
        <SessionHost>
          <Routes>
            <Route path="login" element={<Enter create={false} />} />
            <Route path="register" element={SHOWCASE ? <Navigate to="/login" replace /> : <Enter create />} />
            <Route path="forgot-password" element={SHOWCASE ? <Navigate to="/login" replace /> : <Forgot />} />
            <Route path="finish-sign-up" element={<FinishSignUp />} />
            <Route path="two-step" element={<TwoStep />} />
            <Route path="verify-email" element={<VerifyEmail />} />
            <Route path="privacy" element={<Privacy />} />
            <Route path="terms" element={<Terms />} />
            <Route path="help" element={<Help />} />
            <Route path="reset-password" element={<Reset />} />
            <Route element={<RequireUser><ReauthHost><Outlet /></ReauthHost></RequireUser>}>
              {!SHOWCASE && <Route path="app/draw/:id" element={<Suspense fallback={<div className="boot">Opening the drawing studio…</div>}><DrawStudio /></Suspense>} />}
              {!SHOWCASE && <Route path="app/new" element={<NewAnimation />} />}
              <Route path="app" element={<Shell />}>
                <Route index element={<Overview />} />
                <Route path="animations" element={<Animations />} />
                <Route path="animations/:id" element={<JobPage />} />
                <Route path="drawings" element={<Drawings />} />
                <Route path="trash" element={<Trash />} />
                <Route path="style" element={SHOWCASE ? <Closed what="Style a picture" /> : <StylizePage />} />
                {SHOWCASE && <Route path="new" element={<Closed what="New animation" />} />}
                {SHOWCASE && <Route path="draw/:id" element={<Closed what="Drawing studio" />} />}
                <Route path="credits" element={<Credits />} />
                <Route path="billing" element={<Navigate to="/app/credits" replace />} />
                <Route path="account/:tab?" element={<Account />} />
              </Route>
            </Route>
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </SessionHost>
      </ToastHost>
    </div>
  )
}
