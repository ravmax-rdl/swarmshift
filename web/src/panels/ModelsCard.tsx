import { Chip } from "@/components/ui/badge";
import { type ModelsManifest, modelRows, tunedCaption, tunedRows } from "./model";

export const MODEL_NAMES: Record<string, string> = {
  forecaster: "Task-arrival forecaster",
  task_times: "Task-time model",
  anomaly: "Scan anomaly detector",
  tuned: "Tuned parameters",
};

// The trained models (spec §5.7) as Figma's Model rows: each one's offline test and whether
// the ablation kept it (a dropped model is grey, never red), then the tuned values beside
// the defaults. Simulated, on synthetic data.
export function ModelsCard({ models }: { models: ModelsManifest }) {
  const tuned = tunedRows(models);
  return (
    <div className="flex flex-col px-4 pb-4" data-testid="models-card">
      {modelRows(models).map((r) => (
        <div
          key={r.name}
          className="flex flex-col gap-1 border-b border-line-subtle py-2.5"
          data-testid={`model-${r.name}`}
        >
          <div className="flex items-center justify-between gap-2.5">
            <span className="type-label-13 text-fg">{MODEL_NAMES[r.name] ?? r.name}</span>
            <Chip tone={r.kept ? "success" : "neutral"}>{r.kept ? "Kept" : "Dropped"}</Chip>
          </div>
          <span className="type-mono-12 text-fg-tertiary">
            {r.offline}
            {r.passes !== null && (r.passes ? " · passes" : " · fails")}
          </span>
          <span className="type-body-13 text-fg-secondary">{r.verdict}</span>
        </div>
      ))}
      {tuned.length > 0 && (
        <table className="mt-3 w-full type-mono-12" data-testid="tuned-table">
          <caption className="caption-bottom pt-1.5 text-left type-body-13 text-fg-tertiary">
            {tunedCaption(models)}
          </caption>
          <thead>
            <tr className="text-left text-fg-tertiary">
              <th className="py-1 font-normal">Parameter</th>
              <th className="py-1 text-right font-normal">Tuned</th>
              <th className="py-1 text-right font-normal">Default</th>
            </tr>
          </thead>
          <tbody>
            {tuned.map((t) => (
              <tr key={t.name} className="border-t border-line-subtle">
                <td className="py-1 text-fg">{t.name}</td>
                <td className="py-1 text-right text-fg">{t.tuned}</td>
                <td className="py-1 text-right text-fg-tertiary">{t.default}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <p className="pt-3 type-body-13 text-fg-tertiary">
        A model stays only if it passed its offline test and won on 8 of 10 test seeds. In simulation, synthetic data.
      </p>
    </div>
  );
}
