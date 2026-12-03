// The login's two pieces in the shell (Shell.tsx): the Admin entry in the rail, shown to the admin only, and
// "Sign out" in the account menu, shown only when the app signs people in itself (PM_AUTH=firebase).
import type { CSSProperties } from "react";
import { NavLink, useLocation } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { LogOut, ShieldCheck } from "lucide-react";
import { get } from "../api/client";
import { useAuth } from "./AuthGate";

export type Me = { email: string; name: string; via: string; admin?: boolean };
export const useMe = () => useQuery({ queryKey: ["me"], queryFn: () => get<Me>("/api/me"), staleTime: Infinity });

/** The rail entry. The server decides who is admin (/api/me); the admin API refuses everyone else anyway. */
export function AdminLink() {
  const { data } = useMe();
  const on = useLocation().pathname.startsWith("/admin");
  if (!data?.admin) return null;
  return (
    <NavLink to="/admin" className={`menu-item${on ? " active" : ""}`} aria-label="Admin" style={{ ["--i" as string]: 4 } as CSSProperties} aria-current={on ? "page" : undefined}>
      <ShieldCheck size={24} strokeWidth={1.25} aria-hidden="true" />
      <span>Admin</span>
    </NavLink>
  );
}

export function SignOutItem({ close }: { close: () => void }) {
  const { firebase, signOut } = useAuth();
  if (!firebase) return null;
  return (
    <>
      <div className="pop-sep" />
      <button className="pop-item" onClick={() => { close(); void signOut(); }}><LogOut size={15} /> Sign out</button>
    </>
  );
}
