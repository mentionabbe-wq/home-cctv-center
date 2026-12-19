import { BrowserRouter, Route, Routes } from "react-router";
import { Layout } from "./components/Layout";
import { NAV_ITEMS } from "./components/navigation";
import { NotFoundPage } from "./pages/NotFoundPage";
import { SystemMonitoringPage } from "./pages/SystemMonitoringPage";
import { UpcomingPage } from "./pages/UpcomingPage";

const BUILT: Record<string, React.ReactNode> = {
  "/system": <SystemMonitoringPage />,
};

export function App() {
  return (
    <BrowserRouter>
      <Routes>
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
      </Routes>
    </BrowserRouter>
  );
}
