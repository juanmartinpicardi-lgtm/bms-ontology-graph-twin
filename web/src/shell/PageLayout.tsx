// The one page layout every section uses (the user's layout reference, round 2 item 2):
//
//   Title  ( page | page | page )  subtitle ...................................... aside   <- one row, as a project's
//   ( 0 sub | 1 sub | 2 sub )  ...................................... subAside  <- only where the section has them
//   [ box ][ box ]                                          <- the page's boxes, aligned to the full width
//
// `PageFrame` draws the first row for an area, on the same bar a project's header uses (`.proj-bar`, ProjectLayout),
// so every section starts the same way and the page gets the height (3 Dec 2026). `Page` is the
// body every route renders: an optional sub-tab row, an optional one-line intro with its actions, then the boxes. A
// page never centres itself or caps its width; tests/test_page_layout.py checks that every page renders through it.
import type { CSSProperties, HTMLAttributes, ReactNode } from "react";

export function PageFrame({ title, sub, aside, tabs, label }: {
  title: ReactNode; sub?: ReactNode; aside?: ReactNode; tabs: ReactNode; label: string;
}) {
  return (
    <div className="area-head pl-frame proj-bar area-bar">
      <h1 className="area-title">{title}</h1>
      {tabs && <SubTabs className="proj-tabs" label={label}>{tabs}</SubTabs>}
      {sub && <span className="area-sub ellipsis" title={typeof sub === "string" ? sub : undefined}>{sub}</span>}
      <span className="grow" />
      {aside}
    </div>
  );
}

/** A row of sub-tabs (the setup's steps, a project's pages): the segmented look of the layout reference. */
export function SubTabs({ children, label, aside, after, className }: {
  children: ReactNode; label: string; aside?: ReactNode; className?: string;
  /** right after the tabs, on the same row (a project's group pages, ProjectLayout) */
  after?: ReactNode;
}) {
  return (
    <div className={`pl-subrow${className ? ` ${className}` : ""}`}>
      <nav className="setup-steps pl-subtabs" aria-label={label}>{children}</nav>
      {after}
      {aside && <><span className="grow" /><div className="pl-subaside">{aside}</div></>}
    </div>
  );
}

/**
 * A page's body. `full`: the page fills the height (a 3D view, a grid). `subtabs`: the section's sub-tabs, on their
 * own row above the boxes. `intro` and `actions`: one muted line saying what the page is for, with its controls on
 * the right (no second title: the tab names the page). `drop`: the page takes dropped files (Documents).
 */
export function Page({ children, full, className, style, intro, actions, subtabs, ...rest }: {
  children?: ReactNode; full?: boolean; className?: string; style?: CSSProperties;
  intro?: ReactNode; actions?: ReactNode; subtabs?: ReactNode;
} & Omit<HTMLAttributes<HTMLDivElement>, "children" | "className" | "style">) {
  return (
    <div className={`page${full ? " full" : ""}${className ? ` ${className}` : ""}`} style={style} {...rest}>
      {subtabs}
      {(intro || actions) && (
        <div className="pl-intro">
          {intro && <p className="grow">{intro}</p>}
          {!intro && <span className="grow" />}
          {actions && <div className="pl-actions">{actions}</div>}
        </div>
      )}
      {children}
    </div>
  );
}
