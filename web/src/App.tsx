import { examples } from "./examples";
import { ExamplePage } from "./pages/ExamplePage";
import { Home } from "./pages/Home";

export function App({ path }: { path: string }) {
  if (path === "/") {
    return <Home />;
  }
  const id = /^\/examples\/([^/]+)\/?$/.exec(path)?.[1];
  const example = examples.find((item) => item.id === id);
  if (example !== undefined) {
    return <ExamplePage example={example} />;
  }
  return (
    <main>
      <h1>Page not found</h1>
      <p>
        <a href="/">Go to the home page</a>
      </p>
    </main>
  );
}
