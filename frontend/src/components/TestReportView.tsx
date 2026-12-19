import type { TestReport } from "../services/api";
import { Alert } from "./ui";

export function TestReportView({ report }: { report: TestReport }) {
  return (
    <div className="space-y-3">
      <Alert tone={report.success ? "success" : "error"}>{report.summary}</Alert>
      <ol className="space-y-2">
        {report.steps.map((s, i) => (
          <li key={`${s.key}-${i}`} className="flex gap-3 rounded-lg border border-line bg-navy-900 px-3 py-2">
            <span
              aria-hidden="true"
              className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-xs font-bold ${
                s.ok === true ? "bg-online/20 text-online" : s.ok === false ? "bg-offline/20 text-offline" : "bg-slate-600/30 text-slate-400"
              }`}
            >
              {s.ok === true ? "✓" : s.ok === false ? "✕" : "–"}
            </span>
            <span className="min-w-0">
              <span className="block text-sm font-medium text-slate-200">{s.label}</span>
              <span className="block break-words text-xs text-muted">{s.detail}</span>
            </span>
          </li>
        ))}
      </ol>
      {report.warnings.length > 0 && (
        <div className="space-y-1.5">
          {report.warnings.map((w) => (
            <Alert key={w} tone="warning">{w}</Alert>
          ))}
        </div>
      )}
    </div>
  );
}
