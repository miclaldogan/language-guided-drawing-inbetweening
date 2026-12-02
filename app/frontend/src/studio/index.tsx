import { Navigate, Outlet, Route, Routes } from "react-router-dom"
import "./base.css"
import "./studio.css"
import { Account } from "./account"
import { Enter, Forgot, Reset } from "./auth"
import { Create } from "./create"
import { Drawings } from "./drawings"
import { JobPage } from "./job"
import { Animations, Overview } from "./library"
import { RequireUser, SessionHost, useSession } from "./session"
import { Shell } from "./shell"
import { ToastHost } from "./ui"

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
            <Route path="register" element={<Enter create />} />
            <Route path="forgot-password" element={<Forgot />} />
            <Route path="reset-password" element={<Reset />} />
            <Route element={<RequireUser><Outlet /></RequireUser>}>
              <Route path="app/new" element={<NewAnimation />} />
              <Route path="app" element={<Shell />}>
                <Route index element={<Overview />} />
                <Route path="animations" element={<Animations />} />
                <Route path="animations/:id" element={<JobPage />} />
                <Route path="drawings" element={<Drawings />} />
                <Route path="account" element={<Account />} />
              </Route>
            </Route>
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </SessionHost>
      </ToastHost>
    </div>
  )
}
