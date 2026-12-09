import { fetchInstructions } from "./api";
import { usePoll } from "./usePoll";

export function InstructionsPage() {
  const { data, error } = usePoll(fetchInstructions);

  if (error !== null) {
    return (
      <p className="notice" role="alert">
        {error}
      </p>
    );
  }
  if (data === null) {
    return <p className="muted">Loading the instructions</p>;
  }

  return (
    <>
      <h1>Agent instructions</h1>
      <p className="lede">
        What the UnderCover Agent is told, word for word, for running the queue
        and for working a claim. Read only.
      </p>
      <div className="panel instructions-panel">
        <h2>Running the queue</h2>
        <pre className="instructions">{data.queue}</pre>
      </div>
      <div className="panel instructions-panel">
        <h2>Working a claim</h2>
        <pre className="instructions">{data.claim}</pre>
      </div>
    </>
  );
}
