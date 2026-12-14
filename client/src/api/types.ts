// The shapes the server sends and accepts: feschtgsport/web/schemas.py and
// feschtgsport/settings.py. Change both sides together.

export type Kind = "catalog" | "offers" | "leaflets";

/** A leaflet in the overview. */
export interface LeafletSummary {
  source: string;
  id: string;
  chain: string;
  chainName: string;
  title: string;
  validFrom: string | null;
  validTo: string | null;
  upcoming: boolean;
  isNew: boolean;
  region: string | null;
  pages: number | null;
  offers: number;
  cover: string | null;
  readable: boolean;
  url: string | null;
}

/** A leaflet with everything needed to read it. */
export interface LeafletDetail extends LeafletSummary {
  pageImages: string[];
  pdf: string | null;
}

/** All leaflets valid today or later. */
export interface LeafletList {
  today: string;
  leaflets: LeafletSummary[];
}

/** One promotion. */
export interface Offer {
  source: string;
  id: string;
  chain: string;
  chainName: string;
  title: string;
  brand: string | null;
  description: string | null;
  price: number | null;
  regularPrice: number | null;
  unitPrice: number | null;
  unit: string | null;
  sizeText: string | null;
  validFrom: string | null;
  validTo: string | null;
  conditions: string | null;
  requiresLoyalty: boolean;
  productId: string | null;
  hasProduct: boolean;
  url: string | null;
  image: string | null;
}

/** How many results a chain has for the current search. */
export interface ChainCount {
  chain: string;
  name: string;
  count: number;
}

/** One page of a list, with the totals for the filter. */
export interface Page<T> {
  total: number;
  chains: ChainCount[];
  items: T[];
}

/** One article with its latest price. */
export interface Product {
  chain: string;
  id: string;
  chainName: string;
  name: string;
  brand: string | null;
  sizeText: string | null;
  price: number | null;
  regularPrice: number | null;
  loyaltyPrice: number | null;
  unitPrice: number | null;
  unit: string | null;
  onPromotion: boolean;
  promotionText: string | null;
  category: string | null;
  url: string | null;
  image: string | null;
  firstSeen: string;
  lastSeen: string;
}

/** From this day on, the article cost this much. */
export interface PricePoint {
  date: string;
  price: number | null;
  regularPrice: number | null;
  loyaltyPrice: number | null;
  onPromotion: boolean;
}

/** An article with its price history. */
export interface ProductDetail {
  product: Product;
  history: PricePoint[];
  elsewhere: Product[];
}

/** What the page shows about the data as a whole. */
export interface Status {
  version: string;
  lastCollected: string | null;
  collecting: boolean;
  products: number;
  offers: number;
  leaflets: number;
}

/** What is stored of one chain. */
export interface ChainOverview {
  chain: string;
  name: string;
  products: number;
  offers: number;
  leaflets: number;
}

/** An article that got cheaper or dearer. */
export interface PriceChange extends Product {
  oldPrice: number;
  changed: string;
}

/** What the start page shows besides the leaflets. */
export interface Dashboard {
  chains: ChainOverview[];
  deals: Offer[];
  ending: Offer[];
  cheaper: PriceChange[];
  drops: number;
  rises: number;
}

/** Whether the admin page can be used. */
export interface Session {
  enabled: boolean;
  signedIn: boolean;
}

/** One run of one source. */
export interface Run {
  id: number;
  source: string;
  kind: Kind;
  started: string;
  finished: string | null;
  status: string | null;
  records: number | null;
  requests: number | null;
  error: string | null;
}

/** A source, whether the schedules use it, and how it did last. */
export interface SourceInfo {
  name: string;
  chain: string;
  chainName: string;
  kind: Kind;
  experimental: boolean;
  description: string;
  endpoint: string;
  enabled: boolean;
  lastRun: Run | null;
}

/** Which sources to run: by name, by kind, or every enabled one when both are missing. */
export interface CollectRequest {
  sources?: string[];
  kind?: Kind;
}

/** What one source has delivered so far in the running job. */
export interface JobResult {
  source: string;
  kind: Kind;
  status: string;
  records: number;
  products: number;
  offers: number;
  leaflets: number;
  requests: number;
  error: string | null;
}

/** The running or last background job. */
export interface Job {
  kind: "collect" | "import";
  trigger: string;
  running: boolean;
  started: string;
  finished: string | null;
  error: string | null;
  message: string | null;
  results: JobResult[];
}

/** The background job and the next ones planned. */
export interface JobState {
  job: Job | null;
  nextRuns: { kind: Kind; at: string }[];
}

/** What a source returned when it was tried out; `error` says why it stopped. */
export interface TryResult {
  records: Record<string, unknown>[];
  requests: number;
  error: string | null;
}

/** Size and contents of the database. */
export interface Database {
  path: string;
  bytes: number;
  products: number;
  prices: number;
  offers: number;
  leaflets: number;
}

/** When one kind of source is collected; day 0 is Monday. */
export interface Schedule {
  enabled: boolean;
  times: string[];
  days: number[];
}

/** Everything that can be changed while the app runs. */
export interface Settings {
  plz: string;
  lidlStore: string;
  catalog: Schedule;
  offers: Schedule;
  leaflets: Schedule;
  disabledSources: string[];
  parallel: number;
  terms: string[];
  marktguruApiKey: string;
  marktguruClientKey: string;
}
