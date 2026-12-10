import { type FormEvent, useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Checkbox, Field, Input, Select } from "@/components/ui/field";
import { POLICY_NAME } from "../design/tokens";
import { fetchOptions, type RunOptions, type RunRequest, requestRun, waitForRun } from "../runs";
import { type RunState, RunStatus } from "./RunStatus";

interface Props {
  apiBase: string;
  current?: RunRequest; // the run on screen, used as the form's starting values
}

const message = (e: unknown) => (e instanceof Error ? e.message : String(e));

// The prototype's input step (Figma: New run): pick a scenario and change it, the API
// simulates it, and the viewer opens the new run. Bounds are the server's: the form doesn't
// second-guess them, so a refused value shows the server's reason (noValidate).
export function RunForm({ apiBase, current }: Props) {
  const [options, setOptions] = useState<RunOptions | null>(null);
  const [scenario, setScenario] = useState(current?.scenario ?? "");
  const [policy, setPolicy] = useState(current?.policy ?? "fifo");
  const [seed, setSeed] = useState(String(current?.seed ?? 0));
  const [ordersPct, setOrdersPct] = useState(String(current?.orders_pct ?? 100));
  const [absentPct, setAbsentPct] = useState(current?.absent_pct?.toString() ?? "");
  const [missingPct, setMissingPct] = useState(current?.scans_missing_pct?.toString() ?? "");
  // The trained models: the ones `swarmshift keep` kept, or none (the rules alone).
  const [models, setModels] = useState(current?.models?.length !== 0);
  const [status, setStatus] = useState<{ state: RunState; text: string } | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void fetchOptions(apiBase).then((found) => {
      setOptions(found);
      if (found && !found.scenarios.includes(scenario)) setScenario(found.scenarios[0] ?? "");
    });
  }, [apiBase]); // scenario is only a starting value, so it is not a dependency

  if (!options) return <RunStatus state="asleep" className="m-4">Asking the run server what it can run.</RunStatus>;
  const [seedMin, seedMax] = options.bounds.seed;
  const [ordersMin, ordersMax] = options.bounds.orders_pct;
  const { absent_pct: absentBounds, scans_missing_pct: missingBounds } = options.bounds;
  const share = (value: string) => (value.trim() === "" ? null : Number(value)); // "": the scenario's
  const busy = status !== null && status.state !== "failed";

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setStatus({ state: "queued", text: "Queued: waiting for the server" });
    try {
      const req = {
        scenario,
        policy,
        seed: Number(seed),
        orders_pct: Number(ordersPct),
        absent_pct: share(absentPct),
        scans_missing_pct: share(missingPct),
        models: models ? null : [],
      };
      const job = await requestRun(apiBase, req);
      setStatus({ state: "running", text: `Simulating the shift: ${scenario}, ${POLICY_NAME[policy] ?? policy}, seed ${seed}` });
      const runId = job.status === "done" ? job.run_id : await waitForRun(apiBase, job.id);
      setStatus({ state: "done", text: `New run ready: ${runId}` });
      window.location.search = `?run=${encodeURIComponent(runId)}`;
    } catch (err) {
      setStatus(null);
      setError(message(err));
    }
  };

  return (
    <form aria-label="New run" className="flex flex-col gap-3 p-4" noValidate onSubmit={(e) => void submit(e)}>
      <Field label="Scenario">
        {(id) => (
          <Select id={id} value={scenario} onChange={(e) => setScenario(e.target.value)}>
            {options.scenarios.map((s) => (
              <option key={s}>{s}</option>
            ))}
          </Select>
        )}
      </Field>
      <Field label="Policy">
        {(id) => (
          <Select id={id} value={policy} onChange={(e) => setPolicy(e.target.value)}>
            {options.policies.map((p) => (
              <option key={p} value={p}>
                {POLICY_NAME[p] ?? p}
              </option>
            ))}
          </Select>
        )}
      </Field>
      <div className="grid grid-cols-2 gap-2">
        <Field label="Seed">
          {(id, note, invalid) => (
            <Input
              id={id}
              type="number"
              min={seedMin}
              max={seedMax}
              value={seed}
              aria-describedby={note}
              aria-invalid={invalid}
              onChange={(e) => setSeed(e.target.value)}
            />
          )}
        </Field>
        <Field label="Orders (% of scenario)">
          {(id) => (
            <Input id={id} type="number" min={ordersMin} max={ordersMax} step={10} value={ordersPct} onChange={(e) => setOrdersPct(e.target.value)} />
          )}
        </Field>
        {absentBounds && (
          <Field label="Staff absent (%)">
            {(id) => (
              <Input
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
              <Input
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
      </div>
      <Checkbox label="Use the models the ablation kept" checked={models} onChange={(e) => setModels(e.target.checked)} />
      <Button type="submit" variant="primary" size="md" className="w-full" disabled={busy}>
        Run shift
      </Button>
      {status && <RunStatus state={status.state}>{status.text}</RunStatus>}
      {error && (
        <p className="type-body-13 text-fg-danger" data-testid="run-error">
          {error}
        </p>
      )}
    </form>
  );
}
