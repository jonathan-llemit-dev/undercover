import { useEffect, useState } from "react";

export interface Polled<T> {
  data: T | null;
  error: string | null;
  refresh: () => void;
}

export function usePoll<T>(
  load: () => Promise<T>,
  intervalMs = 2000,
): Polled<T> {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    let current = true;
    const refresh = (): void => {
      load()
        .then((next) => {
          if (current) {
            setData(next);
            setError(null);
          }
        })
        .catch((problem: unknown) => {
          if (current) {
            setError(
              problem instanceof Error
                ? problem.message
                : "Could not reach the backend",
            );
          }
        });
    };
    refresh();
    const timer = setInterval(refresh, intervalMs);
    return () => {
      current = false;
      clearInterval(timer);
    };
  }, [load, intervalMs, revision]);

  return {
    data,
    error,
    refresh: () => {
      setRevision((count) => count + 1);
    },
  };
}
