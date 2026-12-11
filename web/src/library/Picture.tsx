// A library item's picture (equipment_library/pictures.py): a realistic illustration that Nano Banana 3 drew, after
// looking the make and model up, and a second model checked (no logo or text, the right kind of equipment). It is
// never evidence and the page says so wherever the picture is large enough to carry a caption. The thumbnail in the
// list and the header opens the picture large with how it was made.
import { useEffect, useState } from "react";
import { Image as ImageIcon, X } from "lucide-react";
import { rowKey, type Row } from "./types";
import "./library.css";

export type PictureMeta = {
  key: string; url: string; subject: string; kind: string; method: string; illustration: boolean; drawn_by: string;
  searched: boolean; checked_by: string | null; checked: boolean; tries: number; made: string;
  check?: { logo_or_text?: boolean; shows_expected?: boolean; single_object?: boolean; why?: string };
};

const MODELS: Record<string, string> = {
  "gemini-nano-banana-3": "Nano Banana 3", argon: "Gemini 4 Argon", hydrogen: "Gemini 4 Hydrogen", opus: "Claude Opus 5.5",
};
const named = (m: string | null | undefined) => (m ? MODELS[m] ?? m : "");

/** The picture's address for a list row (the API keeps a controller's key apart from the entries'). */
export const pictureUrl = (r: Pick<Row, "id" | "kind">) => `/api/library/pictures/${encodeURIComponent(rowKey(r).replace("c:", "c--"))}`;

/** A small square picture, or a quiet placeholder when the item has none yet. */
export function Thumb({ row, size = 34 }: { row: Pick<Row, "id" | "kind" | "picture">; size?: number }) {
  const [broken, setBroken] = useState(false);
  return (
    <span className="lib-thumb" style={{ width: size, height: size }} aria-hidden>
      {row.picture && !broken ? <img src={pictureUrl(row)} alt="" loading="lazy" decoding="async" onError={() => setBroken(true)} />
        : <ImageIcon size={Math.round(size * 0.42)} />}
    </span>
  );
}

/** How the picture was made, in one sentence a person reads under it. */
export function madeLine(p: PictureMeta) {
  const drew = `Drawn by ${named(p.drawn_by)}${p.searched ? " after looking the model up (web and image search)" : " as a typical example"}`;
  const checked = p.checked ? `checked by ${named(p.checked_by)}: no logo or text, the right kind of equipment` : "not passed by the check";
  return `${drew}, ${checked}. ${p.made}.`;
}

/** The header's picture: a button that opens it large with its caption. */
export function PictureButton({ row, meta }: { row: Row; meta: PictureMeta | null | undefined }) {
  const [open, setOpen] = useState(false);
  if (!row.picture) return null;
  return (
    <>
      <button className="lib-thumb-btn" onClick={() => setOpen(true)} title="Open the picture (an illustration, not a photo of this unit)"
        aria-label={`Open the picture of ${row.model_family}`}>
        <Thumb row={row} size={44} />
      </button>
      {open && <PictureView row={row} meta={meta} close={() => setOpen(false)} />}
    </>
  );
}

function PictureView({ row, meta, close }: { row: Row; meta: PictureMeta | null | undefined; close: () => void }) {
  useEffect(() => {
    const k = (e: KeyboardEvent) => { if (e.key === "Escape") close(); };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [close]);
  return (
    <div className="scrim lib-pic-scrim" data-voice-via="press key Escape: closes the picture" onClick={close} role="dialog" aria-modal aria-label={`Picture of ${row.model_family}`}>
      <figure className="lib-pic" data-voice-via="the picture itself: only keeps a click inside from closing it" onClick={(e) => e.stopPropagation()}>
        <div className="lib-pic-head">
          <div className="grow" style={{ minWidth: 0 }}>
            <b className="ellipsis">{row.model_family}</b>
            <div className="xs mute ellipsis">{row.manufacturer || "ours"} · {row.type_label}</div>
          </div>
          <span className="badge warn" title="Made by a model to show what this kind of unit looks like. Not a photo of the unit, and not evidence of anything about it.">Illustration, not evidence</span>
          <button className="btn ghost icon sm" onClick={close} aria-label="Close"><X size={15} /></button>
        </div>
        <div className="lib-pic-img"><img src={pictureUrl(row)} alt={meta?.subject ?? row.model_family} /></div>
        {meta && (
          <figcaption className="xs mute">
            <div>{meta.subject}. {madeLine(meta)}</div>
            {meta.check?.why && <div>The check saw: {meta.check.why}</div>}
          </figcaption>
        )}
      </figure>
    </div>
  );
}
