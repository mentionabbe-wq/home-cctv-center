import { Link } from "react-router";
import type { NavItem } from "../components/navigation";

/** Halaman untuk modul yang dibangun di fase berikutnya (bukan data palsu). */
export function UpcomingPage({ item }: { item: NavItem }) {
  return (
    <div className="mx-auto max-w-2xl rounded-xl border border-line bg-card p-6">
      <span className="rounded-full bg-primary/15 px-2.5 py-0.5 text-xs font-medium text-primary">
        Dibangun di Fase {item.phase}
      </span>
      <h2 className="mt-3 text-lg font-semibold text-white">{item.label}</h2>
      <p className="mt-2 text-sm text-muted">{item.description}</p>
      <p className="mt-4 text-sm text-slate-300">
        Sementara ini, cek kesehatan sistem di{" "}
        <Link to="/system" className="text-primary hover:underline">
          System Monitoring
        </Link>
        .
      </p>
    </div>
  );
}
