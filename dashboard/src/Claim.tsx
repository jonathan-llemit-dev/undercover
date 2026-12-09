import { useCallback, useState } from "react";

import type { Claim, Customer, Handler, Policy, SectionRead } from "./api";
import {
  fetchClaim,
  fetchCustomer,
  fetchHandlers,
  fetchPolicy,
  payClaim,
  signOff,
} from "./api";
import {
  day,
  documentLabel,
  money,
  statusLabel,
  time,
  typeLabel,
} from "./format";
import { usePoll } from "./usePoll";

interface Bundle {
  claim: Claim;
  policy: Policy;
  customer: Customer;
  handlers: Handler[];
}

export function ClaimPage({ claimId }: Readonly<{ claimId: string }>) {
  const load = useCallback(async (): Promise<Bundle> => {
    const claim = await fetchClaim(claimId);
    const [policy, customer, handlers] = await Promise.all([
      fetchPolicy(claim.policy_id),
      fetchCustomer(claim.customer_id),
      fetchHandlers(),
    ]);
    return { claim, policy, customer, handlers };
  }, [claimId]);

  const { data, error, refresh } = usePoll(load);

  if (error !== null) {
    return (
      <p className="notice" role="alert">
        {error}
      </p>
    );
  }
  if (data === null) {
    return <p className="muted">Loading the claim</p>;
  }

  return (
    <>
      <a className="back" href="#/">
        Back to the queue
      </a>
      <h1>
        <span className="claim-heading-id">{data.claim.claim_id}</span>{" "}
        <span className={`badge ${data.claim.status}`}>
          {statusLabel(data.claim.status)}
        </span>
      </h1>
      <p className="lede">
        {typeLabel(data.claim.claim_type)} · {data.customer.name} ·{" "}
        {money(data.claim.amount_claimed)} claimed · submitted{" "}
        {day(data.claim.submitted_on)}
      </p>
      <div className="grid">
        <div className="claim-column">
          <ClaimDetail claim={data.claim} />
          <StepsPanel claim={data.claim} />
        </div>
        <div className="side-column">
          <DecisionPanel
            claim={data.claim}
            handlers={data.handlers}
            onChanged={refresh}
          />
          <ReadsPanel claim={data.claim} />
          <PolicyPanel policy={data.policy} />
          <CustomerPanel customer={data.customer} />
        </div>
      </div>
    </>
  );
}

function ClaimDetail({ claim }: Readonly<{ claim: Claim }>) {
  return (
    <div className="panel claim-panel">
      <h2>The claim</h2>
      <p className="story">{claim.story}</p>
      <dl>
        <dt>Incident</dt>
        <dd>
          {claim.incident_location}, {day(claim.incident_date)}
        </dd>
        <dt>Claimed</dt>
        <dd className="amount">{money(claim.amount_claimed)}</dd>
      </dl>
      <h2 className="section">What was claimed</h2>
      {claim.items.map((item) => (
        <div className="item-row" key={item.description}>
          <span>
            {item.description}
            <span className="muted"> · {typeLabel(item.category)}</span>
          </span>
          <span className="amount">{money(item.amount)}</span>
        </div>
      ))}
      <h2 className="section">Documents</h2>
      {claim.documents.map((document) => (
        <div className="document" key={document.name}>
          <div className="document-name">
            {document.name}
            <span className="muted"> · {typeLabel(document.type)}</span>
          </div>
          <p className="muted">{document.content}</p>
        </div>
      ))}
    </div>
  );
}

function DecisionPanel({
  claim,
  handlers,
  onChanged,
}: Readonly<{
  claim: Claim;
  handlers: Handler[];
  onChanged: () => void;
}>) {
  return (
    <div className="panel decision-panel">
      <h2>The agent's decision</h2>
      {claim.decision === null ? (
        <p className="muted">The agent has not decided this claim yet.</p>
      ) : (
        <>
          <div className={`verdict ${claim.decision}`}>
            <span className="verdict-word">{typeLabel(claim.decision)}</span>
            {claim.decision === "approve" ? (
              <span className="verdict-sum">
                <span className="verdict-label">Payout</span>
                <span className="verdict-amount">{money(claim.payout)}</span>
              </span>
            ) : (
              <span className="verdict-label">No payout</span>
            )}
          </div>
          {claim.policy_section !== null && (
            <p className="policy-section">{claim.policy_section}</p>
          )}
          {claim.rationale !== null && (
            <p className="rationale">{claim.rationale}</p>
          )}
        </>
      )}
      <Payment state={claim} handlers={handlers} onChanged={onChanged} />
    </div>
  );
}

function Payment({
  state,
  handlers,
  onChanged,
}: Readonly<{
  state: Claim;
  handlers: Handler[];
  onChanged: () => void;
}>) {
  const [chosen, setChosen] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  if (state.payment_status === "paid") {
    return (
      <p className="paid" role="status">
        Paid {money(state.paid_amount)}
      </p>
    );
  }
  if (state.payment_status === "none") {
    return <p className="muted">No payment to make.</p>;
  }

  const handlerId = chosen || handlers[0]?.handler_id || "";

  const run = async (action: () => Promise<Claim>): Promise<void> => {
    setBusy(true);
    setProblem(null);
    try {
      await action();
      onChanged();
    } catch (failure) {
      setProblem(
        failure instanceof Error ? failure.message : "The action did not work",
      );
    }
    setBusy(false);
  };

  const signingOff = state.status === "waiting_for_sign_off";

  return (
    <>
      {signingOff ? (
        <>
          <p className="hold">
            A payment over $1,000 waits for a handler's sign-off.
          </p>
          <div className="actions">
            <select
              aria-label="Handler"
              value={handlerId}
              onChange={(event) => {
                setChosen(event.target.value);
              }}
            >
              {handlers.map((handler) => (
                <option key={handler.handler_id} value={handler.handler_id}>
                  {handler.name}
                </option>
              ))}
            </select>
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                void run(() => signOff(state.claim_id, handlerId));
              }}
            >
              Sign off
            </button>
          </div>
        </>
      ) : (
        <div className="actions">
          <button
            type="button"
            disabled={busy || state.payout === null}
            onClick={() => {
              void run(() => payClaim(state.claim_id, state.payout ?? 0));
            }}
          >
            Pay {money(state.payout)}
          </button>
        </div>
      )}
      {problem !== null && (
        <p className="notice" role="alert">
          {problem}
        </p>
      )}
    </>
  );
}

function readLabel(read: SectionRead): string {
  return `${documentLabel(read.document)} · ${read.section}. ${read.title}`;
}

function ReadsPanel({ claim }: Readonly<{ claim: Claim }>) {
  return (
    <div className="panel reads-panel">
      <h2>What the agent read</h2>
      {claim.reads.length === 0 ? (
        <p className="muted">The agent has not read anything yet.</p>
      ) : (
        claim.reads.map((read, index) => (
          <div
            className="read-row"
            key={`${read.document}-${read.section}-${String(index)}`}
          >
            <span className="read-name">{readLabel(read)}</span>
            <span className="step-time">{time(read.at)}</span>
          </div>
        ))
      )}
    </div>
  );
}

function PolicyPanel({ policy }: Readonly<{ policy: Policy }>) {
  return (
    <div className="panel policy-panel">
      <h2>Policy</h2>
      <dl>
        <dt>Plan</dt>
        <dd>{typeLabel(policy.plan)}</dd>
        <dt>Add-ons</dt>
        <dd>
          {policy.add_ons.length === 0
            ? "None"
            : policy.add_ons.map((addOn) => typeLabel(addOn)).join(", ")}
        </dd>
        <dt>Trip</dt>
        <dd>
          {policy.trip.destination}, {day(policy.trip.departs_on)} to{" "}
          {day(policy.trip.returns_on)}
        </dd>
        <dt>Trip cost</dt>
        <dd className="amount">{money(policy.trip.trip_cost)}</dd>
        <dt>Travelers</dt>
        <dd>{policy.travelers.join(", ")}</dd>
        <dt>Bought</dt>
        <dd>{day(policy.purchased_on)}</dd>
      </dl>
    </div>
  );
}

function CustomerPanel({ customer }: Readonly<{ customer: Customer }>) {
  return (
    <div className="panel customer-panel">
      <h2>Customer</h2>
      <dl>
        <dt>Name</dt>
        <dd>{customer.name}</dd>
        <dt>Email</dt>
        <dd>{customer.email}</dd>
        <dt>Customer since</dt>
        <dd>{day(customer.customer_since)}</dd>
      </dl>
      <h2 className="section">Earlier claims</h2>
      {customer.previous_claims.length === 0 ? (
        <p className="muted">No earlier claims.</p>
      ) : (
        customer.previous_claims.map((earlier) => (
          <div className="item-row" key={earlier.claim_id}>
            <span>
              {earlier.summary}
              <span className="muted">
                {" "}
                · {typeLabel(earlier.claim_type)} · {earlier.outcome}
              </span>
            </span>
            <span className="amount">{money(earlier.amount_paid)}</span>
          </div>
        ))
      )}
    </div>
  );
}

function StepsPanel({ claim }: Readonly<{ claim: Claim }>) {
  return (
    <div className="panel steps-panel">
      <h2>What the agent did</h2>
      {claim.steps.length === 0 ? (
        <p className="muted">The agent has not worked this claim yet.</p>
      ) : (
        <ol className="steps">
          {claim.steps.map((step) => (
            <li key={step.seq}>
              <span className="step-time">{time(step.at)}</span>
              <span>{step.message}</span>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
