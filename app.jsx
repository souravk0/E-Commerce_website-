import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  ShoppingBag,
  Search,
  UserRound,
  Plus,
  X,
  ArrowRight,
  Layers,
  Minus,
} from "lucide-react";
import "./app.css";
const money = (v) => "₹" + v.toLocaleString("en-IN");
async function api(action, data) {
  const r = await fetch(
    "/api/" + action,
    data
      ? {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": document.cookie.match(/csrftoken=([^;]+)/)?.[1],
          },
          body: JSON.stringify(data),
        }
      : {},
  );
  const result = await r.json();
  if (!r.ok) throw Error(result.error);
  return result;
}
function Dashboard({ data: d, choose }) {
  if (!d) return <p>Loading…</p>;
  return (
    <>
      <h2>Sales insights</h2>
      {d.local && (
        <select
          aria-label="Order source"
          value={d.source}
          onChange={(e) => choose(e.target.value)}
        >
          <option value="paid">Baycart · paid orders</option>
          <option value="sample">Fictional sample only</option>
          <option value="simulated">Local simulations only</option>
          <option value="test-paid">Stripe test only</option>
        </select>
      )}
      <p>
        {d.source === "paid"
          ? "Baycart · paid orders only"
          : "Test data only · " + d.source}
      </p>
      {!d.orders && (
        <p>
          {d.source === "paid"
            ? "Insufficient real sales data. No confirmed paid orders."
            : "No orders from this test source."}
        </p>
      )}
      <strong>
        {money(d.total)} · {d.orders} orders
      </strong>
      {Object.entries(d.sales).map(([cat, v]) => (
        <p key={cat}>
          {cat} · {money(v)}
          <progress value={v} max={d.total} />
        </p>
      ))}
      <h3>RFM clusters</h3>
      {d.segments.length
        ? d.segments.map(({ customers, rfm }, i) => (
            <p key={i}>
              {customers} customers · averages {rfm[0]} days since order,{" "}
              {rfm[1]} orders, {money(rfm[2])} spent
            </p>
          ))
        : "Insufficient customers"}
      <h3>Basket rules</h3>
      {d.rules.length
        ? d.rules.map((r) => (
            <p key={r.pair}>
              {r.pair}
              <br />
              Support {r.support} · Confidence {r.confidence} · Lift {r.lift}
            </p>
          ))
        : "Insufficient co-purchases"}
      <h3>Next order value · ANN</h3>
      {d.ann ? (
        <p>
          {d.ann.train} training / {d.ann.test} validation pairs. Mean absolute
          error {money(d.ann.mae)} vs {money(d.ann.baseline)} for the training
          mean. Lower is better.
        </p>
      ) : (
        "Insufficient history for a time-split evaluation."
      )}
    </>
  );
}
function App() {
  const [state, set] = useState({ products: [] }),
    [q, search] = useState(""),
    [cat, filter] = useState("All"),
    [sort, order] = useState("Featured"),
    [panel, show] = useState(""),
    [bag, save] = useState(() => JSON.parse(sessionStorage.bag || "{}")),
    [msg, say] = useState(""),
    [busy, lock] = useState(false),
    [orders, list] = useState([]),
    [data, report] = useState(null);
  const { products, user, staff, mode } = state;
  const items = products.filter((p) => bag[p.id]);
  const total = items.reduce((v, p) => v + p.price * bag[p.id], 0);
  function update(b) {
    sessionStorage.bag = JSON.stringify(b);
    save(b);
    sessionStorage.removeItem("token");
  }
  function change(p, n) {
    update({
      ...bag,
      [p.id]: Math.max(0, Math.min(10, p.stock, (bag[p.id] || 0) + n)),
    });
  }
  async function open(p, source = "paid") {
    say("");
    show(p);
    try {
      if (p === "Account") list((await api("orders")).orders);
      if (p === "Insights") {
        report(null);
        report(await api("report?source=" + source));
      }
    } catch (e) {
      say(e.message);
    }
  }
  useEffect(() => {
    api("state")
      .then((s) => {
        set(s);
        if (location.search === "?orders" && s.user) {
          update({});
          open("Account");
        }
        if (location.search === "?cancel") open("Bag");
        history.replaceState({}, "", "/");
      })
      .catch(() => say("Could not load the shop. Refresh to retry."));
  }, []);
  useEffect(() => {
    if (panel) document.querySelector("dialog").showModal();
  }, [panel]);
  async function submit(e, action) {
    e.preventDefault();
    lock(true);
    say("");
    const d = Object.fromEntries(new FormData(e.currentTarget));
    try {
      if (action === "checkout") {
        d.cart = bag;
        d.token = sessionStorage.token ||= crypto.randomUUID();
        const result = await api(action, d);
        if (result.url) {
          location.assign(result.url);
          return;
        }
        update({});
      } else await api(action, d);
      const s = await api("state");
      set(s);
      if (action === "logout") update({});
      await open(
        action === "checkout" ? "Account" : action === "logout" ? "" : "Bag",
      );
    } catch (e) {
      say(e.message);
      if (action === "checkout") api("state").then(set);
    } finally {
      lock(false);
    }
  }
  const shown = products
    .filter(
      (p) =>
        (cat === "All" || cat === p.category) &&
        (p.name + " " + p.category)
          .toLowerCase()
          .includes(q.trim().toLowerCase()),
    )
    .sort((a, b) =>
      sort === "Featured"
        ? 0
        : sort === "Lowest price"
          ? a.price - b.price
          : b.price - a.price,
    );
  function add(p) {
    return bag[p.id] ? (
      <div className="step">
        <button aria-label="Decrease" onClick={() => change(p, -1)}>
          <Minus />
        </button>
        {bag[p.id]}
        <button
          aria-label="Increase"
          disabled={bag[p.id] >= Math.min(10, p.stock)}
          onClick={() => change(p, 1)}
        >
          <Plus />
        </button>
      </div>
    ) : (
      <button
        className="blue"
        disabled={!p.stock}
        aria-label={"Add " + p.name}
        onClick={() => change(p, 1)}
      >
        {p.stock ? <Plus /> : "Sold out"}
      </button>
    );
  }
  const p = panel;
  return (
    <>
      <header>
        <nav>
          <b>
            <Layers />
            baycart
          </b>
          <label>
            <Search />
            <input
              type="search"
              aria-label="Search products"
              placeholder="Search the market"
              value={q}
              onChange={(e) => search(e.target.value)}
            />
          </label>
          <button onClick={() => open(user ? "Account" : "Sign in")}>
            <UserRound />
            {user ? "Account" : "Sign in"}
          </button>
          <button className="blue" onClick={() => open("Bag")}>
            <ShoppingBag />
            Bag · {Object.values(bag).reduce((a, b) => a + b, 0)}
          </button>
        </nav>
      </header>
      <main>
        {!panel && <output>{msg}</output>}
        {!q && cat === "All" && (
          <section>
            <small>THE SOUND EDIT / 01</small>
            <h1>Find your frequency.</h1>
            <p>Studio Headphones · ₹1,499</p>
            <button onClick={() => open(products[0])}>
              Explore audio <ArrowRight />
            </button>
            <svg className="hero" viewBox="0 0 400 300" aria-hidden="true">
              <defs>
                <linearGradient id="g">
                  <stop stopColor="#aecaff" />
                  <stop offset=".4" stopColor="white" />
                  <stop offset="1" stopColor="#80a8ee" />
                </linearGradient>
              </defs>
              <g transform="rotate(21 200 150)" fill="url(#g)">
                <path
                  d="M88 190V139a112 112 0 01224 0v51"
                  stroke="url(#g)"
                  strokeWidth="29"
                  fill="none"
                />
                {[1, -1].map((i) => (
                  <g
                    key={i}
                    transform={
                      "translate(" +
                      (i === 1 ? 0 : 400) +
                      " 0) scale(" +
                      i +
                      " 1) rotate(-14 100 210)"
                    }
                  >
                    <rect x="62" y="155" width="78" height="111" rx="39" />
                    <rect
                      x="110"
                      y="151"
                      width="42"
                      height="120"
                      rx="20"
                      fill="#47679d"
                    />
                    <rect x="114" y="151" width="42" height="119" rx="21" />
                    <ellipse cx="80" cy="209" rx="23" ry="41" stroke="white" />
                  </g>
                ))}
              </g>
            </svg>
          </section>
        )}
        <div className="tabs">
          {["All", ...new Set(products.map((p) => p.category))].map((c) => (
            <button key={c} aria-pressed={cat === c} onClick={() => filter(c)}>
              {c}
            </button>
          ))}
        </div>
        <div className="row">
          <h2>
            {cat === "All" ? "All products" : cat} <em>{shown.length}</em>
          </h2>
          <select
            aria-label="Sort products"
            onChange={(e) => order(e.target.value)}
          >
            {["Featured", "Lowest price", "Highest price"].map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
        </div>
        {!shown.length && (
          <p>
            {products.length
              ? "No matches. Try another category or search term."
              : "Loading…"}
          </p>
        )}
        <div className="grid">
          {shown.map((p) => (
            <article key={p.id}>
              <button className="detail" onClick={() => open(p)}>
                <span
                  style={{
                    background: [
                      "#e7efff",
                      "#fcece1",
                      "#e1f4ef",
                      "#fff3d9",
                      "#f0ebff",
                    ][p.id % 5],
                  }}
                >
                  {p.icon}
                </span>
                <small>{p.category}</small>
                {p.name}
              </button>
              <div className="row">
                <strong>{money(p.price)}</strong>
                {add(p)}
              </div>
            </article>
          ))}
        </div>
        <footer>
          Baycart · Portfolio store · Test purchases only · No fulfilment
        </footer>
      </main>
      {panel && (
        <dialog onCancel={() => open("")}>
          <div className="row">
            <small>BAYCART / TEST STORE</small>
            <button aria-label="Close" onClick={() => open("")}>
              <X />
            </button>
          </div>
          {typeof p === "object" ? (
            <>
              <span>{p.icon}</span>
              <h2>{p.name}</h2>
              <p>
                {p.category} · {p.stock} available · Illustration
              </p>
              <div className="row">
                <strong>{money(p.price)}</strong>
                {add(p)}
              </div>
              <button className="blue full" onClick={() => open("Bag")}>
                View bag
              </button>
              <h3>Similar picks</h3>
              {products
                .filter((a) => a.category === p.category && a.id !== p.id)
                .sort(
                  (a, b) =>
                    Math.abs(a.price - p.price) - Math.abs(b.price - p.price),
                )
                .slice(0, 3)
                .map((a) => (
                  <button className="full" key={a.id} onClick={() => open(a)}>
                    {a.icon} {a.name} · {money(a.price)}
                  </button>
                ))}
            </>
          ) : p === "Insights" ? (
            <Dashboard
              data={data}
              choose={(source) => open("Insights", source)}
            />
          ) : p === "Account" ? (
            <>
              <h2>{user}</h2>
              <form onSubmit={(e) => submit(e, "logout")}>
                <button>Sign out</button>
              </form>
              {staff && (
                <button onClick={() => open("Insights")}>Insights</button>
              )}
              <h3>Order history</h3>
              <button onClick={() => open("Account")}>Refresh status</button>
              {!orders.length && <p>No orders yet.</p>}
              {orders.map((o) => (
                <article key={o.id}>
                  <strong>
                    #{o.id} · {o.status} · {money(o.total)}
                  </strong>
                  <p>{o.date}</p>
                  {o.items.join(", ")}
                </article>
              ))}
            </>
          ) : p === "Bag" ? (
            <>
              <h2>Your bag</h2>
              {!items.length ? (
                <p>Your bag is empty.</p>
              ) : (
                <>
                  {items.map((a) => (
                    <div className="row" key={a.id}>
                      <p>
                        {a.icon} {a.name}
                        <br />
                        {money(a.price * bag[a.id])}
                      </p>
                      {add(a)}
                    </div>
                  ))}
                  <h3>Total · {money(total)}</h3>
                  <p>{mode} · No real payment or delivery</p>
                  {user ? (
                    <form onSubmit={(e) => submit(e, "checkout")}>
                      <textarea
                        name="address"
                        placeholder="Fictional delivery address"
                        aria-label="Fictional delivery address"
                        required
                        minLength={10}
                        maxLength={300}
                      />
                      <button
                        className="blue full"
                        disabled={busy || mode === "Unavailable"}
                      >
                        Checkout · {money(total)}
                      </button>
                    </form>
                  ) : (
                    <button
                      className="blue full"
                      onClick={() => open("Sign in")}
                    >
                      Sign in to checkout
                    </button>
                  )}
                </>
              )}
            </>
          ) : (
            <form
              onSubmit={(e) => submit(e, p === "Sign in" ? "login" : "signup")}
            >
              <h2>{p}</h2>
              <input
                name="name"
                placeholder="Username"
                aria-label="Username"
                required
              />
              <input
                type="password"
                name="password"
                placeholder="Password · 8+ characters"
                aria-label="Password"
                required
              />
              <button className="blue full" disabled={busy}>
                {p}
              </button>
              <button
                type="button"
                className="full"
                onClick={() =>
                  open(p === "Sign in" ? "Create account" : "Sign in")
                }
              >
                {p === "Sign in" ? "Create account" : "Sign in"}
              </button>
            </form>
          )}
          <output role="alert">{msg}</output>
        </dialog>
      )}
    </>
  );
}
createRoot(document.getElementById("root")).render(<App />);
