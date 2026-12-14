import { lazy, Suspense } from "react";
import { Header } from "./components/Header";
import { Link } from "./components/Link";
import { Note } from "./components/Message";
import { LeafletsPage } from "./leaflets/LeafletsPage";
import { usePath } from "./lib/router";
import { OffersPage } from "./offers/OffersPage";
import { PricesPage } from "./prices/PricesPage";

// opened by few visitors or only after a click, so they load when needed
const Reader = lazy(() => import("./leaflets/Reader").then((module) => ({ default: module.Reader })));
const ProductPage = lazy(() => import("./prices/ProductPage").then((module) => ({ default: module.ProductPage })));
const AdminPage = lazy(() => import("./admin/AdminPage").then((module) => ({ default: module.AdminPage })));

/** The view that belongs to the address. */
function View({ path }: { path: string[] }) {
  const [view = "", first, ...rest] = path;
  const id = rest.join("/");
  if (view === "" || (view === "flugblatt" && first && id)) {
    return (
      <>
        <LeafletsPage />
        {view && <Reader key={`${first}/${id}`} source={first} id={id} />}
      </>
    );
  }
  if (view === "aktionen") {
    return <OffersPage />;
  }
  if (view === "preise") {
    return first && id ? <ProductPage key={`${first}/${id}`} chain={first} id={id} /> : <PricesPage />;
  }
  if (view === "verwaltung") {
    return <AdminPage tab={first ?? ""} />;
  }
  return (
    <Note>
      Diese Seite gibt es nicht. <Link href="/">Zu den Flugblättern</Link>
    </Note>
  );
}

/** The whole page: header and the view for the current address. */
export function App() {
  const path = usePath();
  return (
    <>
      <Header active={path[0] ?? ""} />
      <main>
        <Suspense fallback={<div className="loading" aria-busy="true" />}>
          <View path={path} />
        </Suspense>
      </main>
    </>
  );
}
