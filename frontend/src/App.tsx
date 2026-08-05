import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { BottomNav } from "./components/BottomNav";
import { ProtectedRoute } from "./components/ProtectedRoute";
import Home from "./pages/Home";
import Wardrobe from "./pages/Wardrobe";
import Chat from "./pages/Chat";
import Visualize from "./pages/Visualize";
import Profile from "./pages/Profile";
import Auth from "./pages/Auth";
import Saved from "./pages/Saved";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        {/* Public route */}
        <Route path="/auth" element={<Auth />} />

        {/* Protected routes — all share the BottomNav shell */}
        <Route
          path="/*"
          element={
            <ProtectedRoute>
              <div className="app-shell">
                <BottomNav />
                <div className="app-main">
                  <Routes>
                    <Route path="/" element={<Home />} />
                    <Route path="/wardrobe" element={<Wardrobe />} />
                    <Route path="/chat" element={<Chat />} />
                    <Route path="/visualize" element={<Visualize />} />
                    <Route path="/saved" element={<Saved />} />
                    <Route path="/profile" element={<Profile />} />
                    <Route path="*" element={<Navigate to="/" replace />} />
                  </Routes>
                </div>
              </div>
            </ProtectedRoute>
          }
        />
      </Routes>
    </BrowserRouter>
  );
}
