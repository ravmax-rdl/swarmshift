import { type FormEvent, type ReactNode, useEffect, useId, useState } from "react";
import { Button } from "@/components/ui/button";
import { fetchOptions, type RunOptions, type RunRequest, requestRun, waitForRun } from "../runs";

interface Props {
  apiBase: string;
  current?: RunRequest; // the run on screen, used as the form's starting values
}

const message = (e: unknown) => (e instanceof Error ? e.message : String(e));

// A label tied to its control by id, so the control's name is the label alone.
function Field({ label, children }: { label: string; children: (id: string) => ReactNode }) {
  const id = useId();
  return (
    <div className="flex flex-col gap-1 text-[11px]">
      <label htmlFor={id}>{label}</label>
      {children(id)}
    </div>
  );
}

// The prototype's input step: pick a scenario and change it, the API simulates it, and the
// viewer opens the new run. Bounds are the server's: the form doesn't second-guess them, so
// a refused value shows the server's reason (noValidate).
export function RunForm({ apiBase, current }: Props) {
  const [options, setOptions] = useState<RunOptions | null>(null);
  const [scenario, setScenario] = useState(current?.scenario ?? "");
  const [policy, setPolicy] = useState(current?.policy ?? "fifo");
  const [seed, setSeed] = useState(String(current?.seed ?? 0));
  const [ordersPct, setOrdersPct] = useState(String(current?.orders_pct ?? 100));
  const [absentPct, setAbsentPct] = useState(current?.absent_pct?.toString() ?? "");
  const [missingPct, setMissingPct] = useState(current?.scans_missing_pct?.toString() ?? "");
  // The trained models: the ones `swarmshift keep` kept, or none (the rules alone).
  const [models, setModels] = useState(current?.models?.length === 0 ? "off" : "kept");
  const [status, setStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void fetchOptions(apiBase).then((found) => {
      setOptions(found);
      if (found && !found.scenarios.includes(scenario)) setScenario(found.scenarios[0] ?? "");
    });
  }, [apiBase]); // scenario is only a starting value, so it is not a dependency

  if (!options) return null;
  const [seedMin, seedMax] = options.bounds.seed;
  const [ordersMin, ordersMax] = options.bounds.orders_pct;
  const { absent_pct: absentBounds, scans_missing_pct: missingBounds } = options.bounds;
  const share = (value: string) => (value.trim() === "" ? null : Number(value)); // "": the scenario's

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setStatus("Queued");
    try {
      const req = {
        scenario,
        policy,
        seed: Number(seed),
        orders_pct: Number(ordersPct),
        absent_pct: share(absentPct),
        scans_missing_pct: share(missingPct),
        models: models === "off" ? [] : null,
      };
      const job = await requestRun(apiBase, req);
      setStatus("Simulating the shift");
      const runId = job.status === "done" ? job.run_id : await waitForRun(apiBase, job.id);
      window.location.search = `?run=${encodeURIComponent(runId)}`;
    } catch (err) {
      setStatus(null);
      setError(message(err));
    }
  };

  return (
    <form
      aria-label="New run"
      className="mt-4 flex flex-wrap items-end gap-3 rounded-xl border border-border p-3 [&_input]:w-[9ch]"
      noValidate onSubmit={(e) => void submit(e)}>
      <Field label="Scenario">
        {(id) => (
          <select id={id} value={scenario} onChange={(e) => setScenario(e.target.value)}>
            {options.scenarios.map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        )}
      </Field>
      <Field label="Policy">
        {(id) => (
          <select id={id} value={policy} onChange={(e) => setPolicy(e.target.value)}>
            {options.policies.map((p) => (
              <option key={p}>{p}</option>
            ))}
          </select>
        )}
      </Field>
      <Field label="Seed">
        {(id) => (
          <input
            id={id}
            type="number"
            min={seedMin}
            max={seedMax}
            value={seed}
            onChange={(e) => setSeed(e.target.value)}
          />
        )}
      </Field>
      <Field label="Orders (% of the scenario)">
        {(id) => (
          <input
            id={id}
            type="number"
            min={ordersMin}
            max={ordersMax}
            step={10}
            value={ordersPct}
            onChange={(e) => setOrdersPct(e.target.value)}
          />
        )}
      </Field>
      {absentBounds && (
        <Field label="Staff absent (%)">
          {(id) => (
            <input
              id={id}
              type="number"
              min={absentBounds[0]}
              max={absentBounds[1]}
              placeholder="scenario's"
              value={absentPct}
              onChange={(e) => setAbsentPct(e.target.value)}
            />
          )}
        </Field>
      )}
      {missingBounds && (
        <Field label="Scans missing (%)">
          {(id) => (
            <input
              id={id}
              type="number"
              min={missingBounds[0]}
              max={missingBounds[1]}
              placeholder="scenario's"
              value={missingPct}
              onChange={(e) => setMissingPct(e.target.value)}
            />
          )}
        </Field>
      )}
      <Field label="Models">
        {(id) => (
          <select id={id} value={models} onChange={(e) => setModels(e.target.value)}>
            <option value="kept">kept</option>
            <option value="off">off (rules only)</option>
          </select>
        )}
      </Field>
      <Button type="submit" disabled={status !== null}>
        Run
      </Button>
      {status && (
        <span role="status" className="text-foreground">
          {status}…
        </span>
      )}
      {error && (
        <span className="text-bad" data-testid="run-error">
          {error}
        </span>
      )}
    </form>
  );
}
