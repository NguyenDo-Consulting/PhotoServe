import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router";
import SettingsLayout from "./components/SettingsLayout";
import Dashboard from "./pages/Dashboard";
import Login from "./pages/Login";
import Nas from "./pages/Nas";
import Password from "./pages/Password";
import WakeHours from "./pages/WakeHours";
import "./style.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Dashboard />} />
        <Route path="/login" element={<Login />} />
        <Route path="/settings" element={<SettingsLayout />}>
          <Route index element={<Navigate to="wake" replace />} />
          <Route path="wake" element={<WakeHours />} />
          <Route path="nas" element={<Nas />} />
          <Route path="password" element={<Password />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  </StrictMode>,
);
