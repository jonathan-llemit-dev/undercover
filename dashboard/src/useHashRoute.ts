import { useEffect, useState } from "react";

export function useHashRoute(): string {
  const [route, setRoute] = useState(
    () => window.location.hash.slice(1) || "/",
  );

  useEffect(() => {
    const onChange = (): void => {
      setRoute(window.location.hash.slice(1) || "/");
    };
    window.addEventListener("hashchange", onChange);
    return () => {
      window.removeEventListener("hashchange", onChange);
    };
  }, []);

  return route;
}
