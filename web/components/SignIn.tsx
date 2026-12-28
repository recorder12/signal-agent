"use client";
import { useState } from "react";

export function SignIn() {
  const [password, setPassword] = useState("");
  const [trouble, setTrouble] = useState("");
  const [busy, setBusy] = useState(false);
  const go = async (e: React.FormEvent) => {
    e.preventDefault(); setBusy(true); setTrouble("");
    const r = await fetch("/api/admin/login", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ password }) }).catch(() => null);
    if (r?.ok) { window.location.reload(); return; }
    setTrouble((await r?.json().catch(() => null))?.error ?? "The site did not answer. Try again."); setBusy(false);
  };
  return <form className="signin" onSubmit={go}><label>Password<input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></label>
    <button className="more" disabled={busy}>{busy ? "Signing in" : "Sign in"}</button>{trouble && <p className="down" role="alert">{trouble}</p>}</form>;
}
