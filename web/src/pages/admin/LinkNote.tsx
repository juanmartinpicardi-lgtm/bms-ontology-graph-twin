// The set-password link the admin sends by hand, after an invite, an approved request or "New password link".
// Nothing is emailed, by the app or by Firebase.
import { Copy } from "lucide-react";
import { useApp } from "../../state";

export type Sent = { link: string; code: string; expiresAt: string };

export function LinkNote({ email, name, sent }: { email: string; name?: string; sent: Sent }) {
  const { toast } = useApp();
  const until = new Date(sent.expiresAt).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
  const first = name?.includes(",") ? name.split(",")[1].trim() : name?.split(" ")[0];
  const message = `Hi${first ? ` ${first}` : ""}, you're in. Open this link to choose your password for Graph Builder: ${sent.link}\nIt works once, until ${until}. Tell me if it runs out and I'll send a new one.`;
  return (
    <div className="note accent" role="status" style={{ display: "grid", gap: 8 }}>
      <span>
        Send this link to {email} yourself (no email goes out). On it they choose their password and land in the app.
        It works once, until {until};
        New password link makes a fresh one at any time (and the older one stops working).
      </span>
      <div className="row" style={{ gap: 8 }}>
        <input className="input grow" readOnly value={sent.link} aria-label="Set-password link" onFocus={(e) => e.currentTarget.select()} />
        <button className="btn sm" type="button" onClick={() => navigator.clipboard.writeText(sent.link).then(() => toast("Link copied"))}>
          <Copy size={14} /> Copy link
        </button>
        <button className="btn ghost sm" type="button" onClick={() => navigator.clipboard.writeText(message).then(() => toast("Message copied, ready to paste"))}>
          Copy a message to send
        </button>
      </div>
    </div>
  );
}
