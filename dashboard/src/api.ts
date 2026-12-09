export type Status =
  | "waiting"
  | "in_progress"
  | "waiting_for_sign_off"
  | "decided"
  | "needs_handler";

export type PaymentStatus = "none" | "pending" | "paid";

export type TodoStatus = "todo" | "in_progress" | "done" | "left_for_handler";

export interface Todo {
  title: string;
  status: TodoStatus;
}

export interface Run {
  run_id: string;
  cap: number;
  started_at: string;
  finished_at: string | null;
  summary: string | null;
  todos: Todo[];
  claims: string[];
  waiting: QueueClaim[];
  slots_left: number;
}

export interface QueueClaim {
  claim_id: string;
  customer_id: string;
  customer_name: string;
  claim_type: string;
  submitted_on: string;
  summary: string;
  amount_claimed: number;
  status: Status;
}

export interface Item {
  description: string;
  category: string;
  amount: number;
}

export interface ClaimDocument {
  name: string;
  type: string;
  content: string;
}

export interface Step {
  seq: number;
  at: string;
  message: string;
}

export interface SectionRead {
  document: string;
  section: string;
  title: string;
  at: string;
}

export interface Claim {
  claim_id: string;
  policy_id: string;
  customer_id: string;
  claim_type: string;
  submitted_on: string;
  incident_date: string;
  incident_location: string;
  summary: string;
  story: string;
  amount_claimed: number;
  items: Item[];
  documents: ClaimDocument[];
  status: Status;
  decision: string | null;
  payout: number | null;
  rationale: string | null;
  policy_section: string | null;
  decided_at: string | null;
  payment_status: PaymentStatus;
  paid_amount: number | null;
  signed_off_by: string | null;
  signed_off_at: string | null;
  steps: Step[];
  reads: SectionRead[];
}

export interface Policy {
  policy_id: string;
  customer_id: string;
  plan: string;
  add_ons: string[];
  purchased_on: string;
  sold_through: string;
  trip: {
    destination: string;
    departs_on: string;
    returns_on: string;
    trip_cost: number;
  };
  travelers: string[];
  status: string;
}

export interface EarlierClaim {
  claim_id: string;
  filed_on: string;
  incident_date: string;
  claim_type: string;
  summary: string;
  outcome: string;
  amount_paid: number;
}

export interface Customer {
  customer_id: string;
  name: string;
  email: string;
  phone: string;
  date_of_birth: string;
  address: { street: string; city: string; state: string; zip: string };
  customer_since: string;
  previous_claims: EarlierClaim[];
}

export interface Handler {
  handler_id: string;
  name: string;
  role: string;
  email: string;
  can_approve_over_limit: boolean;
}

async function get<T>(path: string): Promise<T> {
  const response = await fetch(path);
  if (!response.ok) {
    throw new Error(`Could not read ${path}: ${String(response.status)}`);
  }
  return (await response.json()) as T;
}

async function post<T>(path: string, body: unknown): Promise<T> {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    const failure = (await response.json()) as { detail?: string };
    throw new Error(failure.detail ?? `Could not post to ${path}`);
  }
  return (await response.json()) as T;
}

export const fetchQueue = (): Promise<QueueClaim[]> => get("/api/queue");

export const fetchRun = (): Promise<Run | null> => get("/api/run");

export const fetchClaim = (claimId: string): Promise<Claim> =>
  get(`/api/claims/${claimId}`);

export const fetchPolicy = (policyId: string): Promise<Policy> =>
  get(`/api/policies/${policyId}`);

export const fetchCustomer = (customerId: string): Promise<Customer> =>
  get(`/api/customers/${customerId}`);

export const fetchHandlers = (): Promise<Handler[]> => get("/api/handlers");

export const fetchInstructions = (): Promise<{
  queue: string;
  claim: string;
}> => get("/api/instructions");

export const signOff = (claimId: string, handlerId: string): Promise<Claim> =>
  post(`/api/claims/${claimId}/sign-off`, { handler_id: handlerId });

export const payClaim = (claimId: string, amount: number): Promise<Claim> =>
  post(`/api/claims/${claimId}/pay`, { amount });
