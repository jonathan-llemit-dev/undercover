import { ClaimPage } from "./Claim";
import { InstructionsPage } from "./Instructions";
import { QueuePage } from "./Queue";
import { useHashRoute } from "./useHashRoute";

function page(route: string) {
  if (route.startsWith("/claims/")) {
    return <ClaimPage claimId={route.slice("/claims/".length)} />;
  }
  if (route === "/instructions") {
    return <InstructionsPage />;
  }
  return <QueuePage />;
}

function current(route: string, path: string): "page" | undefined {
  const inQueue = path === "/" && route.startsWith("/claims/");
  return route === path || inQueue ? "page" : undefined;
}

export function App() {
  const route = useHashRoute();
  return (
    <div className="app">
      <header className="masthead">
        <a className="wordmark" href="#/">
          UnderCover <span>claims pilot</span>
        </a>
        <nav>
          <a href="#/" aria-current={current(route, "/")}>
            Queue
          </a>
          <a
            href="#/instructions"
            aria-current={current(route, "/instructions")}
          >
            Agent instructions
          </a>
        </nav>
      </header>
      <main>{page(route)}</main>
    </div>
  );
}
