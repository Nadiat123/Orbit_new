import { ToastProvider } from "./components/ui/Toast.jsx";
import { LibraryView } from "./components/library/LibraryView.jsx";
import { Workspace } from "./components/workspace/Workspace.jsx";
import { useHashRoute } from "./hooks/useHashRoute.js";

export default function App() {
  const route = useHashRoute();
  return (
    <ToastProvider>
      {route.name === "survey" ? <Workspace key={route.id} sessionId={route.id} tab={route.tab} /> : <LibraryView />}
    </ToastProvider>
  );
}
