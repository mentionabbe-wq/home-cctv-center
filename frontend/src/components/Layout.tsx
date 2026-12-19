import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router";
import { useAuth } from "../hooks/useAuth";
import { Icon } from "./Icon";
import { NAV_ITEMS } from "./navigation";

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <nav className="flex h-full flex-col gap-1 p-3" aria-label="Navigasi utama">
      <div className="mb-4 flex items-center gap-3 px-3 pt-2">
        <img src="/icon.svg" alt="" className="h-8 w-8" />
        <div>
          <div className="text-sm font-semibold text-white">Home CCTV Center</div>
          <div className="text-xs text-muted">Smart NVR</div>
        </div>
      </div>
      {NAV_ITEMS.map((item) => (
        <NavLink
          key={item.to}
          to={item.to}
          end={item.to === "/"}
          onClick={onNavigate}
          className={({ isActive }) =>
            `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition-colors ${
              isActive
                ? "bg-primary/15 font-medium text-primary"
                : "text-slate-300 hover:bg-card-hover hover:text-white"
            }`
          }
        >
          <Icon path={item.icon} />
          <span>{item.label}</span>
        </NavLink>
      ))}
      <UserBox />
    </nav>
  );
}

const ROLE_LABEL = { admin: "Admin", operator: "Operator", viewer: "Penonton" } as const;

function UserBox() {
  const { user, logout } = useAuth();
  if (!user) return null;
  return (
    <div className="mt-auto border-t border-line px-3 pb-[env(safe-area-inset-bottom)] pt-3">
      <div className="text-sm font-medium text-white">{user.username}</div>
      <div className="text-xs text-muted">{ROLE_LABEL[user.role]}</div>
      <div className="mt-2 flex gap-3 text-xs">
        <Link to="/change-password" className="text-primary hover:underline">
          Ganti password
        </Link>
        <button onClick={() => void logout()} className="text-slate-300 hover:text-white">
          Keluar
        </button>
      </div>
    </div>
  );
}

/** Tab bawah di HP: halaman yang paling sering dibuka + tombol menu. */
const TAB_PATHS = ["/", "/live", "/playback", "/events"];
const TAB_SHORT: Record<string, string> = { "/": "Beranda", "/live": "Live", "/playback": "Playback", "/events": "Event" };

function BottomTabs({ onMenu }: { onMenu: () => void }) {
  return (
    <nav aria-label="Navigasi cepat"
      className="fixed inset-x-0 bottom-0 z-30 flex border-t border-line bg-navy-950/95 pb-[env(safe-area-inset-bottom)] backdrop-blur lg:hidden">
      {NAV_ITEMS.filter((i) => TAB_PATHS.includes(i.to)).map((item) => (
        <NavLink key={item.to} to={item.to} end={item.to === "/"}
          className={({ isActive }) =>
            `flex min-h-14 flex-1 flex-col items-center justify-center gap-0.5 text-[11px] ${
              isActive ? "text-primary" : "text-slate-400"
            }`
          }>
          <Icon path={item.icon} className="h-5 w-5" />
          {TAB_SHORT[item.to]}
        </NavLink>
      ))}
      <button onClick={onMenu} aria-label="Menu lainnya"
        className="flex min-h-14 flex-1 flex-col items-center justify-center gap-0.5 text-[11px] text-slate-400">
        <Icon path="M4 6h16M4 12h16M4 18h16" className="h-5 w-5" />
        Menu
      </button>
    </nav>
  );
}

export function Layout() {
  const [open, setOpen] = useState(false);
  const location = useLocation();
  const current = NAV_ITEMS.find((i) =>
    i.to === "/" ? location.pathname === "/" : location.pathname.startsWith(i.to),
  );

  useEffect(() => setOpen(false), [location.pathname]);

  useEffect(() => {
    document.title = current ? `${current.label} · Home CCTV Center` : "Home CCTV Center";
  }, [current]);

  return (
    <div className="flex h-full">
      {/* Sidebar desktop */}
      <aside className="hidden w-64 shrink-0 border-r border-line bg-navy-950 lg:block">
        <Sidebar />
      </aside>

      {/* Drawer mobile */}
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true">
          <button
            className="absolute inset-0 bg-black/60"
            aria-label="Tutup menu"
            onClick={() => setOpen(false)}
          />
          <aside className="absolute inset-y-0 left-0 w-72 overflow-y-auto bg-navy-950 pt-[env(safe-area-inset-top)] shadow-xl">
            <Sidebar onNavigate={() => setOpen(false)} />
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center gap-3 border-b border-line bg-navy-900/95 px-4 pb-3 pt-[calc(env(safe-area-inset-top)+0.75rem)] backdrop-blur lg:px-6">
          <button
            className="-ml-1 rounded-lg p-2 text-slate-300 hover:bg-card lg:hidden"
            aria-label="Buka menu"
            onClick={() => setOpen(true)}
          >
            <Icon path="M4 6h16M4 12h16M4 18h16" className="h-6 w-6" />
          </button>
          <h1 className="text-lg font-semibold text-white">{current?.label ?? "Home CCTV Center"}</h1>
        </header>
        <main className="flex-1 overflow-y-auto px-4 py-5 pb-[calc(env(safe-area-inset-bottom)+5rem)] lg:px-6 lg:pb-5">
          <Outlet />
        </main>
        <BottomTabs onMenu={() => setOpen(true)} />
      </div>
    </div>
  );
}
