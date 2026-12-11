// The equipment library as the API gives it (api/library.py, equipment_library/workspace.py).
import type { PictureMeta } from "./Picture";
export type Kind = "model" | "representative" | "controller";
export type Row = {
  id: string; kind: Kind; manufacturer: string; family: string; type_label: string; model_family: string;
  model_codes: string[]; status: string; approved_by: string | null; documents: number; slots: string[];
  points: number; point_list: boolean; protocols: string[]; seen_in: number; proposed_by: string | null; graphic: boolean;
  picture?: boolean; // an illustration is kept for it (library/pictures/)
};
export type Facet = { value: string; count: number; label?: string };
export type DocType = { value: string; label: string; slot: string };
export type Lib = {
  entries: Row[]; controllers: Row[];
  facets: Record<"brand" | "type" | "kind" | "status" | "protocol", Facet[]>;
  slots: { key: string; label: string }[]; doc_types: DocType[];
  counts: { models: number; with_point_list: number; waiting: number; stand_ins_waiting: number; controllers: number;
    with_documents: number; documents: number; drawn: number; pictured?: number };
};
export type Doc = {
  id: string; type: string; type_label: string; slot: string; title: string; url?: string; fetched?: string;
  version?: string; pages?: number; note?: string; method?: string; added_by?: string; read: boolean; cited_pages?: number[];
  file?: string; // the library's own copy, when it has read the document (api/library.py)
  sections?: Section[]; section?: Section; // the slots a read document also fills, and the one this row is shown for
};
/** Pages inside a read document that fill another slot (an installation manual's wiring diagrams), found by rule. */
export type Section = { slot: string; pages: number[]; more: number; why: string[]; method: string };
export type Slot = { key: string; label: string; what: string; types: string[]; needed: boolean; documents: Doc[] };
export type Point = {
  name: string; object: string; protocol: string; class: string | null; units?: string; access?: string;
  description?: string; document?: string; page?: number | null; confidence?: number;
};
export type Graphic = {
  available: boolean; template: string | null; why: string | null; points_on?: number; points_off?: number;
  options?: string[]; placed?: Record<string, string>;
};
export type EntryDetail = { entry: Record<string, any>; documents: Doc[]; points: Point[]; slots: Slot[]; graphic: Graphic; picture?: PictureMeta | null };
export type ControllerDetail = {
  controller: Record<string, any>; io: { kind: string; count: number; what: string }[];
  sources: { field: string; document: string; page: number | null; url?: string }[]; documents: Doc[]; slots: Slot[];
  picture?: PictureMeta | null;
};
/** A row's key in the list and in the address: a controller's id is kept apart from the entries'. */
export const rowKey = (r: Pick<Row, "id" | "kind">) => (r.kind === "controller" ? `c:${r.id}` : r.id);
export const STATUS: Record<string, string> = { approved: "good", proposed: "warn", rejected: "bad" };
export const PROTOCOLS: Record<string, string> = {
  bacnet_ip: "BACnet/IP", bacnet_mstp: "BACnet MS/TP", modbus_rtu: "Modbus RTU", modbus_tcp: "Modbus TCP",
  lonworks: "LonWorks", n2: "N2", gateway: "Gateway", none: "None",
};
