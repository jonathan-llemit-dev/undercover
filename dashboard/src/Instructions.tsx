import { fetchInstructions } from "./api";
import { usePoll } from "./usePoll";

export function InstructionsPage() {
  const { data, error } = usePoll(fetchInstructions);

  if (error !== null) {
    return <p className="notice">{error}</p>;
  }
  if (data === null) {
    return <p className="muted">Loading the instructions</p>;
  }

  return (
    <>
      <h1>Agent instructions</h1>
      <p className="lede">
        What the UnderCover Agent is told, word for word. Read only.
      </p>
      <div className="panel">
        <pre className="instructions">{data.text}</pre>
      </div>
    </>
  );
}
