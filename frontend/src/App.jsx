import { Link, Route, Routes } from "react-router-dom";
import Home from "./pages/Home.jsx";
import Group from "./pages/Group.jsx";

export default function App({ signOut }) {
  return (
    <>
      <header className="top">
        <Link to="/" className="brand">Secret Santa, Sorted</Link>
        <button className="ghost" onClick={signOut}>Sign out</button>
      </header>
      <main className="auth-page">
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/g/:id" element={<Group />} />
        </Routes>
      </main>
    </>
  );
}
