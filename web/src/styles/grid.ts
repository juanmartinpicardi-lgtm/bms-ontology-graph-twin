// The data grid's look (AG Grid), in the app's design language (docs/design-language.md): the page's tokens, so it
// follows light and dark; headers in the rows' colour, uppercase and letter-spaced (components.css); thin row lines;
// near-square corners; regular weights. Every grid in the app uses this one theme.
import {
  CellApiModule, CellStyleModule, ClientSideRowModelApiModule, ClientSideRowModelModule, ColumnApiModule, EventApiModule, ModuleRegistry, QuickFilterModule,
  RenderApiModule, RowApiModule, RowSelectionModule, RowStyleModule, ScrollApiModule, SelectEditorModule, TextEditorModule,
  TooltipModule, ValidationModule, themeQuartz } from "ag-grid-community";

export const gridTheme = themeQuartz.withParams({
  backgroundColor: "var(--surface)",
  foregroundColor: "var(--text)",
  textColor: "var(--text)",
  headerBackgroundColor: "var(--surface)",
  headerTextColor: "var(--text)",
  headerFontSize: 12,
  headerFontWeight: 500,
  headerColumnBorder: false,
  headerRowBorder: { color: "var(--line-strong)" },
  borderColor: "var(--line)",
  wrapperBorder: { color: "var(--line-strong)" },
  wrapperBorderRadius: 4,
  borderRadius: 4,
  rowBorder: { color: "var(--line)" },
  rowHoverColor: "var(--surface-2)",
  selectedRowBackgroundColor: "var(--accent-soft)",
  oddRowBackgroundColor: "var(--surface)",
  accentColor: "var(--accent)",
  inputBorder: { color: "var(--input-line)" },
  inputBackgroundColor: "var(--input-bg)",
  menuBackgroundColor: "var(--surface)",
  menuBorder: { color: "var(--line-strong)" },
  menuShadow: "none",
  popupShadow: "var(--shadow-lg)",
  cardShadow: "none",
  dragAndDropImageShadow: "none",
  checkboxBorderRadius: 2,
  fontFamily: "inherit",
  fontSize: 13,
  rowHeight: 34,
  headerHeight: 36,
  spacing: 6,
});

// Only the grid features the three tables use (Review, Data tables, Point schedule), not AllCommunityModule: the grid's
// script shrinks by more than half (ux-review S3). The voice and screen actions use the column, row, cell and scroll
// APIs (dock/screen.ts), and the client-side row model's API (forEachNodeAfterFilterAndSort: voice reads, selects and
// accepts the rows shown; without it a production build finds no rows, AG Grid error #200). In development the validation module names any feature a table uses but misses here.
ModuleRegistry.registerModules([
  ClientSideRowModelModule, ClientSideRowModelApiModule, RowSelectionModule, QuickFilterModule, TextEditorModule, SelectEditorModule, TooltipModule,
  CellStyleModule, RowStyleModule, ColumnApiModule, RowApiModule, ScrollApiModule, CellApiModule, RenderApiModule,
  EventApiModule, ...(import.meta.env.DEV ? [ValidationModule] : []),
]);
