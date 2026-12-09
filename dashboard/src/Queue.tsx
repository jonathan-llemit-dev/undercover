import { useCallback } from "react";

import type { QueueClaim, Run, Status } from "./api";
import { fetchQueue, fetchRun } from "./api";
import { day, money, statusLabel, todoLabel, typeLabel } from "./format";
import { usePoll } from "./usePoll";

const STATUSES: Status[] = [
  "waiting",
  "in_progress",
  "waiting_for_sign_off",
  "decided",
  "needs_handler",
];

function Counts({ claims }: Readonly<{ claims: QueueClaim[] }>) {
  return (
    <div className="counts">
      {STATUSES.map((status) => {
        const count = claims.filter((claim) => claim.status === status).length;
        return (
          <p className={`count ${status}`} key={status}>
            <strong>{count}</strong>
            {statusLabel(status)}
          </p>
        );
      })}
    </div>
  );
}

function RunPanel({ run }: Readonly<{ run: Run | null }>) {
  return (
    <div className="panel">
      <h2>This run</h2>
      {run === null ? (
        <p className="muted">No run yet.</p>
      ) : (
        <>
          <p className="run-fact">Capped at {run.cap} claims</p>
          <p className="run-fact">
            {run.claims.length} of {run.cap} worked
          </p>
          {run.todos.length === 0 ? (
            <p className="muted">No to-dos yet.</p>
          ) : (
            <ol className="todos">
              {run.todos.map((todo, index) => (
                <li key={`${String(index)}-${todo.title}`}>
                  <span className={`badge todo-${todo.status}`}>
                    {todoLabel(todo.status)}
                  </span>
                  <span>{todo.title}</span>
                </li>
              ))}
            </ol>
          )}
          {run.summary !== null && (
            <p className="run-summary">
              <strong>Summary</strong> {run.summary}
            </p>
          )}
        </>
      )}
    </div>
  );
}

function QueueRow({ claim }: Readonly<{ claim: QueueClaim }>) {
  return (
    <tr>
      <td>
        <a className="claim-id" href={`#/claims/${claim.claim_id}`}>
          {claim.claim_id}
        </a>
      </td>
      <td>{claim.customer_name}</td>
      <td>{typeLabel(claim.claim_type)}</td>
      <td className="amount">{money(claim.amount_claimed)}</td>
      <td className="muted">{day(claim.submitted_on)}</td>
      <td>
        <span className={`badge ${claim.status}`}>
          {statusLabel(claim.status)}
        </span>
      </td>
    </tr>
  );
}

export function QueuePage() {
  const load = useCallback(async () => {
    const [run, claims] = await Promise.all([fetchRun(), fetchQueue()]);
    return { run, claims };
  }, []);
  const { data, error } = usePoll(load);

  if (error !== null) {
    return <p className="notice">{error}</p>;
  }
  if (data === null) {
    return <p className="muted">Loading the queue</p>;
  }

  return (
    <>
      <h1>Claims queue</h1>
      <p className="lede">
        Every claim, with where it stands. The page refreshes itself while the
        agent works.
      </p>
      <Counts claims={data.claims} />
      <RunPanel run={data.run} />
      <div className="panel">
        <table>
          <thead>
            <tr>
              <th>Claim</th>
              <th>Customer</th>
              <th>Type</th>
              <th>Claimed</th>
              <th>Submitted</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {data.claims.map((claim) => (
              <QueueRow claim={claim} key={claim.claim_id} />
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
