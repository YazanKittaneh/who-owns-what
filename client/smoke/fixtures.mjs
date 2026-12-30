// Invented records only. Never paste real parcel, owner or contact data here.
export const PIN = "12345678901234";
const OTHER_PIN = "12345678901235";

const parcel = (pin, housenumber) => ({
  pin,
  housenumber,
  streetname: "SAMPLE ST",
  address: `${housenumber} SAMPLE ST`,
  city: "CHICAGO",
  state: "IL",
  zip: "60601",
  owner_id: "SYNTHETIC-1",
  owner_name: "SYNTHETIC HOLDINGS LLC",
  mailing_address: "1 EXAMPLE PLZ",
  mailing_city: "CHICAGO",
  mailing_state: "IL",
  mailing_zip: "60601",
  units_res: null,
  land_class: "211",
  building_class: null,
  lat: "41.88",
  lng: "-87.63",
  ward: "42",
  community_area: "LOOP",
  census_tract: null,
  permits_total: 11,
  violations_open: 22,
  violations_total: 33,
  requests_311_total: 44,
  annual_tax_sale_count: 0,
  scavenger_tax_sale_count: 0,
  tax_sale_event_count: 0,
  latest_tax_sale_year: null,
  latest_tax_sale_buyer_name: null,
  latest_tax_sale_sold_at_sale: null,
  total_tax_sale_amount_paid: 0,
  recorder_doc_count: 0,
  mortgage_doc_count: 0,
  quitclaim_doc_count: 0,
  foreclosure_doc_count: 0,
  latest_recorder_doc_date: null,
  latest_mortgage_date: null,
  latest_mortgage_amount: null,
  latest_quitclaim_date: null,
  latest_quitclaim_amount: null,
  propstream_records: [],
});

const addrs = [parcel(PIN, "100"), parcel(OTHER_PIN, "102")];
const owner = { owner_id: "SYNTHETIC-1", owner_name: "SYNTHETIC HOLDINGS LLC", parcel_count: 2 };

export const API = {
  "/api/address": { geosearch: { pin: PIN }, addrs },
  "/api/address/search": { result: [parcel(PIN, "100")] },
  "/api/address/buildinginfo": { result: [parcel(PIN, "100")] },
  "/api/address/aggregate": { result: [] },
  "/api/address/overview-map": { result: addrs, total_count: 2, truncated: false },
  "/api/address/nearby": { seed: { pin: PIN, radius_m: 150 }, result: [] },
  "/api/address/indicatorhistory": {
    schema: "standard",
    result: [
      {
        month: "2024-01",
        permits_total: 1,
        violations_total: 1,
        violations_open: 1,
        service_requests_total: 1,
      },
    ],
  },
  "/api/business-linkage": { pin: PIN, summary: null, matches: [], degraded: false },
  "/api/owner/current": { owner, result: addrs },
  "/api/owner/search-by-area": {
    seed: { pin: PIN, address: "100 SAMPLE ST", lat: 41.88, lng: -87.63, land_class: "211" },
    filters: {},
    result: [
      {
        ...owner,
        owner_key: "SYNTHETIC-1",
        nearest_distance_m: 12,
        same_owner: false,
        building_type_counts: [],
        parcels: [{ pin: OTHER_PIN, address: "102 SAMPLE ST", lat: 41.88, lng: -87.63 }],
      },
    ],
  },
};
