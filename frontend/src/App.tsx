import { BrowserRouter, Route, Routes } from "react-router";
import { Layout } from "./components/Layout";
import { NAV_ITEMS } from "./components/navigation";
import { RequireAuth } from "./components/RequireAuth";
import { AuthProvider } from "./hooks/useAuth";
import { ChangePasswordPage } from "./pages/ChangePasswordPage";
import { LoginPage } from "./pages/LoginPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { SystemMonitoringPage } from "./pages/SystemMonitoringPage";
import { UpcomingPage } from "./pages/UpcomingPage";

const BUILT: Record<string, React.ReactNode> = {
  "/system": <SystemMonitoringPage />,
};

export function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/change-password" element={<ChangePasswordPage />} />
          <Route element={<RequireAuth />}>
            <Route element={<Layout />}>
              {NAV_ITEMS.map((item) => (
                <Route
                  key={item.to}
                  path={item.to}
                  element={BUILT[item.to] ?? <UpcomingPage item={item} />}
                />
              ))}
              <Route path="*" element={<NotFoundPage />} />
            </Route>
          </Route>
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
