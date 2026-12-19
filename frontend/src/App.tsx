import { lazy, Suspense } from "react";
import { BrowserRouter, Route, Routes } from "react-router";
import { Layout } from "./components/Layout";
import { NAV_ITEMS } from "./components/navigation";
import { RequireAuth } from "./components/RequireAuth";
import { AuthProvider } from "./hooks/useAuth";
import { CameraDetailPage } from "./pages/CameraDetailPage";
import { CameraNewPage } from "./pages/CameraNewPage";
import { CamerasPage } from "./pages/CamerasPage";
import { ChangePasswordPage } from "./pages/ChangePasswordPage";
import { DashboardPage } from "./pages/DashboardPage";
import { EventsPage } from "./pages/EventsPage";
import { LivePage } from "./pages/LivePage";
import { LoginPage } from "./pages/LoginPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { RecordingsPage } from "./pages/RecordingsPage";
import { SettingsPage } from "./pages/SettingsPage";
import { StoragePage } from "./pages/StoragePage";
import { SystemMonitoringPage } from "./pages/SystemMonitoringPage";
import { UpcomingPage } from "./pages/UpcomingPage";

// Playback memuat hls.js (~400 KB): dipisah agar halaman lain tetap ringan di HP.
const PlaybackPage = lazy(() => import("./pages/PlaybackPage").then((m) => ({ default: m.PlaybackPage })));

const BUILT: Record<string, React.ReactNode> = {
  "/": <DashboardPage />,
  "/live": <LivePage />,
  "/playback": (
    <Suspense fallback={<p className="text-sm text-muted">Memuat…</p>}>
      <PlaybackPage />
    </Suspense>
  ),
  "/recordings": <RecordingsPage />,
  "/events": <EventsPage />,
  "/cameras": <CamerasPage />,
  "/storage": <StoragePage />,
  "/system": <SystemMonitoringPage />,
  "/settings": <SettingsPage />,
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
              <Route path="/cameras/new" element={<CameraNewPage />} />
              <Route path="/cameras/:id" element={<CameraDetailPage />} />
              <Route path="*" element={<NotFoundPage />} />
            </Route>
          </Route>
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
