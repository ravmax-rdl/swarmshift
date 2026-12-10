import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { type ModelsManifest, modelRows, tunedCaption, tunedRows } from "./model";

const NAMES: Record<string, string> = {
  forecaster: "Task-arrival forecaster",
  task_times: "Task-time model",
  anomaly: "Scan anomaly detector",
  tuned: "Tuned parameters",
};

// The trained models (spec §5.7): each one's offline test, whether the ablation kept it,
// and the tuned values beside the defaults. Simulated, on synthetic data.
export function ModelsCard({ models }: { models: ModelsManifest }) {
  const tuned = tunedRows(models);
  return (
    <Card data-testid="models-card">
      <CardHeader>
        <CardTitle>Models</CardTitle>
        <span className="text-[11px]">kept only where they beat the rules alone</span>
      </CardHeader>
      <CardContent className="flex flex-col gap-2 text-xs">
        {modelRows(models).map((r) => (
          <div key={r.name} className="rounded-md border border-border px-2 py-1.5" data-testid={`model-${r.name}`}>
            <div className="flex items-center justify-between gap-2">
              <span className="text-foreground">{NAMES[r.name] ?? r.name}</span>
              <Badge variant={r.kept ? "ok" : "default"}>{r.kept ? "✓ kept" : "not kept"}</Badge>
            </div>
            <div className="mt-0.5 text-[11px]">
              Offline: {r.offline}
              {r.passes !== null && (r.passes ? ", passes" : ", fails")}
            </div>
            <div className="text-[11px]">{r.verdict}</div>
          </div>
        ))}
        {tuned.length > 0 && (
          <table className="mt-1 w-full text-[11px] tabular-nums" data-testid="tuned-table">
            <caption className="caption-bottom pt-0.5 text-left">{tunedCaption(models)}</caption>
            <thead>
              <tr className="text-left">
                <th className="font-normal">Parameter</th>
                <th className="text-right font-normal">Tuned</th>
                <th className="text-right font-normal">Default</th>
              </tr>
            </thead>
            <tbody>
              {tuned.map((t) => (
                <tr key={t.name}>
                  <td className="text-foreground">{t.name}</td>
                  <td className="text-right text-foreground">{t.tuned}</td>
                  <td className="text-right">{t.default}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <p className="text-[11px]">In simulation, synthetic data.</p>
      </CardContent>
    </Card>
  );
}
