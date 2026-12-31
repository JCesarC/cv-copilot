import { Home } from "./pages/Home";

export function App({ path }: { path: string }) {
  if (path === "/") {
    return <Home />;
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
