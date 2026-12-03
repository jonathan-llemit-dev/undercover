import type { QueueClaim, Status } from "./api";
import { fetchQueue } from "./api";
import { day, money, statusLabel, typeLabel } from "./format";
import { usePoll } from "./usePoll";

const STATUSES: Status[] = [
  "waiting",
  "in_progress",
  "waiting_for_sign_off",
  "decided",
];

function Counts({ claims }: Readonly<{ claims: QueueClaim[] }>) {
  return (
    <div className="counts">
      {STATUSES.map((status) => {
        const count = claims.filter((claim) => claim.status === status).length;
        return (
          <p className="count" key={status}>
            <strong>{count}</strong>
            {statusLabel(status)}
          </p>
        );
      })}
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
  const { data, error } = usePoll(fetchQueue);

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
      <Counts claims={data} />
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
            {data.map((claim) => (
              <QueueRow claim={claim} key={claim.claim_id} />
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
