(function () {
  const STORAGE_KEY = "autoteenindus_demo_db_v2";

  function todayIso() {
    return new Date().toISOString().slice(0, 10);
  }

  function offsetDay(days) {
    const dt = new Date();
    dt.setDate(dt.getDate() + days);
    return dt.toISOString().slice(0, 10);
  }

  function normPlate(p) {
    return String(p || "").toUpperCase().replace(/\s+/g, "");
  }

  function formatPlate(p) {
    const cleaned = String(p || "").trim().toUpperCase();
    const compact = normPlate(cleaned);
    const m = compact.match(/^(\d{1,4})([A-Z]{2,3})$/);
    return m ? `${m[1]} ${m[2]}` : cleaned;
  }

  function createSeedDb() {
    const d0 = offsetDay(0);
    const d1 = offsetDay(1);
    const d2 = offsetDay(2);
    const d3 = offsetDay(3);
    const d4 = offsetDay(4);
    const d5 = offsetDay(5);
    return {
      nextIds: { vehicle: 16, order: 16, work: 20, part: 12, photo: 1 },
      settings: {
        service_name: "Autoteenindus (1 tõstuk) • DEMO",
        owner_name: "Omanik",
        worker_name: "Töötaja",
        worker_percent: "40",
        parts_site_url: "https://aeromotors.ee/",
        parts_site_name: "Aeromotors.ee",
        mnt_site_url: "https://eteenindus.mnt.ee/public/soidukTaustakontroll.jsf",
        morning_shift_end: "17:00",
        owner_pin: "1234",
        quick_works: JSON.stringify([
          { title: "Õli ja filtrite vahetus", price: 45 },
          { title: "Rehvivahetus (4 tk)", price: 55 },
          { title: "Piduriklotside vahetus", price: 50 },
          { title: "Veermiku kontroll", price: 25 },
          { title: "Arvutidiagnostika", price: 35 },
        ]),
      },
      vehicles: [
        { id: 1, plate: "482 BNK", plate_normalized: "482BNK", make_model: "VW Passat B8 2.0 TDI", vin: "WVWZZZ3CZGE112233", last_name: "Tamm", first_name: "Andres", phone: "+372 5123 4567", next_visit_notes: "Järgmisel korral kontrollida tagumisi piduriklotse" },
        { id: 2, plate: "719 TLL", plate_normalized: "719TLL", make_model: "Audi A4 B9", vin: "WAUZZZF49HA045678", last_name: "Kask", first_name: "Martin", phone: "+372 5598 1122", next_visit_notes: "" },
        { id: 3, plate: "305 EST", plate_normalized: "305EST", make_model: "Toyota RAV4 Hybrid", vin: "JTMWRREV10D098765", last_name: "Ivanov", first_name: "Aleksei", phone: "+372 5644 7788", next_visit_notes: "" },
        { id: 4, plate: "912 MNT", plate_normalized: "912MNT", make_model: "BMW 320d F30", vin: "WBA3D31050J554433", last_name: "Saar", first_name: "Kristjan", phone: "+372 5011 9900", next_visit_notes: "" },
        { id: 5, plate: "154 KLM", plate_normalized: "154KLM", make_model: "Škoda Octavia 1.4 TSI", vin: "TMBJC7NE3G0123456", last_name: "Petrov", first_name: "Dmitri", phone: "+372 5832 1045", next_visit_notes: "" },
        { id: 6, plate: "604 VLP", plate_normalized: "604VLP", make_model: "Volvo XC60 D4", vin: "YV1DZ8256F2654321", last_name: "Mägi", first_name: "Toomas", phone: "+372 5210 3344", next_visit_notes: "" },
        { id: 7, plate: "238 BGT", plate_normalized: "238BGT", make_model: "Honda CR-V 2.0", vin: "SHSRE5750DU019283", last_name: "Koppel", first_name: "Priit", phone: "+372 5345 6677", next_visit_notes: "" },
        { id: 8, plate: "841 KSR", plate_normalized: "841KSR", make_model: "Mercedes-Benz E220d", vin: "WDD2130041A123789", last_name: "Lepik", first_name: "Raivo", phone: "+372 5099 2211", next_visit_notes: "" },
        { id: 9, plate: "517 MKR", plate_normalized: "517MKR", make_model: "Ford Focus 1.5 TDCi", vin: "WF06XXGCC6GA44556", last_name: "Karu", first_name: "Jaanus", phone: "+372 5678 9012", next_visit_notes: "" },
        { id: 10, plate: "390 NRT", plate_normalized: "390NRT", make_model: "Kia Sportage 1.6", vin: "U5YPH814AGL112244", last_name: "Ilves", first_name: "Kadri", phone: "+372 5511 4455", next_visit_notes: "" },
        { id: 11, plate: "772 BTR", plate_normalized: "772BTR", make_model: "VW Golf 7 1.6 TDI", vin: "WVWZZZAUZFP098123", last_name: "Oja", first_name: "Marko", phone: "+372 5812 3490", next_visit_notes: "" },
        { id: 12, plate: "129 HJK", plate_normalized: "129HJK", make_model: "Nissan Qashqai 1.3", vin: "SJNFAAJ11U2334455", last_name: "Pärn", first_name: "Laura", phone: "+372 5444 8899", next_visit_notes: "" },
        { id: 13, plate: "965 PRN", plate_normalized: "965PRN", make_model: "Audi Q5 2.0 TDI", vin: "WAUZZZ8R4FA077889", last_name: "Rebane", first_name: "Siim", phone: "+372 5199 6633", next_visit_notes: "" },
        { id: 14, plate: "408 TKU", plate_normalized: "408TKU", make_model: "Toyota Corolla 1.8", vin: "NMTBZ3BE90R055667", last_name: "Sepp", first_name: "Marek", phone: "+372 5333 7711", next_visit_notes: "" },
      ],
      orders: [
        // Day 0 (today)
        { id: 4, vehicle_id: 4, scheduled_date: d0, scheduled_time: "08:00", duration_hours: 1, master_role: "worker", status: "ready", mileage: 211000, complaint: "ABS anduri viga, õhufiltri vahetus", payment_method: "", payment_status: "paid" },
        { id: 1, vehicle_id: 1, scheduled_date: d0, scheduled_time: "09:00", duration_hours: 2, master_role: "worker", status: "on_lift", mileage: 184200, complaint: "Kolks esisillas, korraline hooldus (õli + filtrid)", payment_method: "", payment_status: "paid" },
        { id: 2, vehicle_id: 2, scheduled_date: d0, scheduled_time: "12:00", duration_hours: 2, master_role: "worker", status: "waiting_parts", mileage: 142500, complaint: "Jahutusvedeliku leke veepumba juurest", payment_method: "", payment_status: "paid" },
        { id: 5, vehicle_id: 5, scheduled_date: d0, scheduled_time: "14:00", duration_hours: 1, master_role: "worker", status: "completed", mileage: 129400, complaint: "Rehvivahetus + tasakaalustamine", payment_method: "debt", payment_status: "unpaid" },
        { id: 3, vehicle_id: 3, scheduled_date: d0, scheduled_time: "16:00", duration_hours: 2, master_role: "owner", status: "scheduled", mileage: 96300, complaint: "Esipiduriketaste ja klotside vahetus", payment_method: "", payment_status: "paid" },
        // Day +1
        { id: 6, vehicle_id: 6, scheduled_date: d1, scheduled_time: "09:00", duration_hours: 3, master_role: "worker", status: "scheduled", mileage: 178500, complaint: "Hammasrihma komplekti ja veepumba vahetus", payment_method: "", payment_status: "paid" },
        { id: 7, vehicle_id: 7, scheduled_date: d1, scheduled_time: "14:00", duration_hours: 1, master_role: "worker", status: "scheduled", mileage: 134000, complaint: "Õli ja filtrite vahetus", payment_method: "", payment_status: "paid" },
        { id: 8, vehicle_id: 8, scheduled_date: d1, scheduled_time: "17:00", duration_hours: 2, master_role: "owner", status: "scheduled", mileage: 162300, complaint: "Tagapiduriklotside ja ketaste vahetus", payment_method: "", payment_status: "paid" },
        // Day +2
        { id: 9, vehicle_id: 9, scheduled_date: d2, scheduled_time: "08:00", duration_hours: 2, master_role: "worker", status: "scheduled", mileage: 195400, complaint: "Esiamortide ja tugilaagrite vahetus", payment_method: "", payment_status: "paid" },
        { id: 10, vehicle_id: 10, scheduled_date: d2, scheduled_time: "11:00", duration_hours: 1, master_role: "worker", status: "scheduled", mileage: 88200, complaint: "Veermiku kontroll ja arvutidiagnostika", payment_method: "", payment_status: "paid" },
        { id: 11, vehicle_id: 11, scheduled_date: d2, scheduled_time: "15:00", duration_hours: 3, master_role: "owner", status: "scheduled", mileage: 204100, complaint: "Siduri komplekti vahetus", payment_method: "", payment_status: "paid" },
        // Day +3
        { id: 12, vehicle_id: 12, scheduled_date: d3, scheduled_time: "10:00", duration_hours: 2, master_role: "worker", status: "scheduled", mileage: 74600, complaint: "Korraline hooldus + pidurivedeliku vahetus", payment_method: "", payment_status: "paid" },
        { id: 13, vehicle_id: 13, scheduled_date: d3, scheduled_time: "13:00", duration_hours: 3, master_role: "worker", status: "scheduled", mileage: 158900, complaint: "Rattalaagri vahetus ja esisilla remont", payment_method: "", payment_status: "paid" },
        // Day +4
        { id: 14, vehicle_id: 14, scheduled_date: d4, scheduled_time: "09:00", duration_hours: 1, master_role: "worker", status: "scheduled", mileage: 112300, complaint: "Rehvivahetus (4 tk) + sildade kontroll", payment_method: "", payment_status: "paid" },
        // Day +5
        { id: 15, vehicle_id: 6, scheduled_date: d5, scheduled_time: "11:00", duration_hours: 2, master_role: "owner", status: "scheduled", mileage: 178700, complaint: "Kliimasüsteemi kontroll ja täitmine", payment_method: "", payment_status: "paid" },
      ],
      works: [
        { id: 1, order_id: 1, title: "Õli ja õlifiltri vahetus", price: 45, master_role: "worker", done: 1 },
        { id: 2, order_id: 1, title: "Esistabilisaatori varraste vahetus", price: 60, master_role: "worker", done: 1 },
        { id: 3, order_id: 1, title: "Tagasilla kontroll", price: 25, master_role: "worker", done: 0 },
        { id: 4, order_id: 2, title: "Jahutussüsteemi survetest", price: 30, master_role: "worker", done: 1 },
        { id: 5, order_id: 2, title: "Veepumba ja rihma vahetus", price: 140, master_role: "worker", done: 0 },
        { id: 6, order_id: 3, title: "Esipidurite vahetus", price: 80, master_role: "owner", done: 0 },
        { id: 7, order_id: 4, title: "Arvutidiagnostika", price: 35, master_role: "owner", done: 1 },
        { id: 8, order_id: 4, title: "ABS anduri vahetus", price: 45, master_role: "worker", done: 1 },
        { id: 9, order_id: 5, title: "Rehvivahetus (4 tk)", price: 55, master_role: "worker", done: 1 },
      ],
      parts: [
        { id: 1, order_id: 1, name: "Mootoriõli Castrol 5W-30 5L", article: "CAS-5W30", qty: 1, cost_price: 38, sell_price: 55, status: "installed" },
        { id: 2, order_id: 1, name: "Stabikavarras Lemförder", article: "3691501", qty: 2, cost_price: 18, sell_price: 29, status: "arrived" },
        { id: 3, order_id: 2, name: "Veepump INA", article: "538073210", qty: 1, cost_price: 85, sell_price: 125, status: "to_order" },
        { id: 4, order_id: 3, name: "Piduriketas Brembo", article: "09.A417.11", qty: 2, cost_price: 46, sell_price: 68, status: "arrived" },
        { id: 5, order_id: 3, name: "Piduriklotsid ATE", article: "13.0460-5642", qty: 1, cost_price: 42, sell_price: 62, status: "to_order" },
        { id: 6, order_id: 4, name: "ABS andur Bosch", article: "0986594571", qty: 1, cost_price: 32, sell_price: 49, status: "installed" },
      ],
      photos: [],
    };
  }

  function loadDb() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) return JSON.parse(raw);
    } catch (_) {}
    const seed = createSeedDb();
    saveDb(seed);
    return seed;
  }

  function saveDb(db) {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(db));
  }

  function enrichOrder(db, o) {
    const v = db.vehicles.find((x) => x.id === o.vehicle_id) || {};
    const works = db.works.filter((w) => w.order_id === o.id);
    const parts = db.parts.filter((p) => p.order_id === o.id);
    const photos = db.photos.filter((ph) => ph.order_id === o.id);
    const works_total = works.reduce((s, w) => s + Number(w.price || 0), 0);
    const parts_sell_total = parts.reduce((s, p) => s + Number(p.sell_price || 0) * Number(p.qty || 1), 0);
    const parts_cost_total = parts.reduce((s, p) => s + Number(p.cost_price || 0) * Number(p.qty || 1), 0);
    return {
      ...o,
      plate: v.plate || "",
      make_model: v.make_model || "",
      vin: v.vin || "",
      last_name: v.last_name || "",
      first_name: v.first_name || "",
      phone: v.phone || "",
      next_visit_notes: v.next_visit_notes || "",
      works,
      parts,
      photos,
      works_total,
      parts_sell_total,
      parts_cost_total,
      grand_total: works_total + parts_sell_total,
    };
  }

  window.demoApi = async function (url, options = {}) {
    const db = loadDb();
    const method = (options.method || "GET").toUpperCase();
    const body = options.body ? JSON.parse(options.body) : {};
    const parsed = new URL(url, window.location.origin);
    const path = parsed.pathname;
    const qs = parsed.searchParams;

    // --- role handling (demo only: the real server enforces this with an HttpOnly session cookie) ---
    const role = () => sessionStorage.getItem("demo_role") === "owner" ? "owner" : "worker";
    const fail = (message, status) => Object.assign(new Error(message), { status });
    const OWNER_ONLY = [
      ["PUT", /^\/api\/settings$/], ["POST", /^\/api\/reset$/], ["GET", /^\/api\/reports$/],
      ["GET", /^\/api\/stats$/], ["DELETE", /^\/api\/vehicles\/\d+$/],
    ];
    if (OWNER_ONLY.some(([m, re]) => m === method && re.test(path)) && role() !== "owner") {
      throw fail("Vajalik omaniku sisselogimine", 403);
    }
    const pinIsDefault = () => (db.settings.owner_pin || "1234") === "1234";
    const me = () => ({ role: role(), ...(role() === "owner" ? { pin_is_default: pinIsDefault() } : {}) });
    const visibleSettings = () => {
      const { owner_pin, ...rest } = db.settings;
      if (role() !== "owner") delete rest.worker_percent;
      return rest;
    };

    if (path === "/api/me" && method === "GET") return me();
    if (path === "/api/login" && method === "POST") {
      if (String(body.pin || "") !== (db.settings.owner_pin || "1234")) throw fail("Vale PIN-kood", 401);
      sessionStorage.setItem("demo_role", "owner");
      return me();
    }
    if (path === "/api/logout" && method === "POST") {
      sessionStorage.removeItem("demo_role");
      return { role: "worker" };
    }

    if (path === "/api/bootstrap" && method === "GET") {
      return { today: todayIso(), settings: visibleSettings(), ...me() };
    }

    if (path === "/api/settings") {
      if (method === "PUT") {
        const { owner_pin, ...rest } = body;
        Object.assign(db.settings, rest);
        if (owner_pin && String(owner_pin).trim()) {
          if (String(owner_pin).trim().length < 4) throw fail("PIN peab olema vähemalt 4 märki", 400);
          if (String(owner_pin).trim() === "1234") throw fail("Vali mõni muu PIN kui vaikimisi 1234", 400);
          db.settings.owner_pin = String(owner_pin).trim();
        }
        saveDb(db);
      }
      return visibleSettings();
    }

    if (path === "/api/reset" && method === "POST") {
      db.vehicles = [];
      db.orders = [];
      db.works = [];
      db.parts = [];
      db.photos = [];
      saveDb(db);
      return { ok: true };
    }

    if (path === "/api/clients" && method === "GET") {
      const q = (qs.get("q") || "").trim().toLowerCase();
      const seen = new Map();
      for (const v of db.vehicles) {
        const key = `${v.last_name}|${v.first_name}|${v.phone}`;
        if (!seen.has(key)) {
          seen.set(key, { id: v.client_id || v.id, last_name: v.last_name, first_name: v.first_name, phone: v.phone, plates: [] });
        }
        seen.get(key).plates.push(v.plate);
      }
      return Array.from(seen.values())
        .filter((c) => !q || (c.last_name || "").toLowerCase().includes(q) || (c.first_name || "").toLowerCase().includes(q) || (c.phone || "").toLowerCase().includes(q))
        .map((c) => ({ ...c, plates: c.plates.join(", ") }));
    }

    if (path === "/api/vehicles" && method === "GET") {
      const q = (qs.get("q") || "").trim().toLowerCase();
      const qNorm = normPlate(q).toLowerCase();
      return db.vehicles
        .filter((v) => {
          if (!q) return true;
          return (
            v.plate_normalized.toLowerCase().includes(qNorm) ||
            (v.vin || "").toLowerCase().includes(q) ||
            (v.make_model || "").toLowerCase().includes(q) ||
            (v.last_name || "").toLowerCase().includes(q) ||
            (v.first_name || "").toLowerCase().includes(q) ||
            (v.phone || "").toLowerCase().includes(q)
          );
        })
        .map((v) => ({
          ...v,
          client_vehicles_count: db.vehicles.filter((x) => (x.client_id || x.id) === (v.client_id || v.id)).length,
          orders_count: db.orders.filter((o) => o.vehicle_id === v.id).length,
        }));
    }

    if (path.startsWith("/api/vehicles/")) {
      const vid = Number(path.split("/")[3]);
      const idx = db.vehicles.findIndex((x) => x.id === vid);
      if (idx < 0) throw new Error("Autot ei leitud");
      if (method === "DELETE") {
        db.vehicles.splice(idx, 1);
        const removedOrderIds = new Set(db.orders.filter((o) => o.vehicle_id === vid).map((o) => o.id));
        db.orders = db.orders.filter((o) => o.vehicle_id !== vid);
        db.works = db.works.filter((w) => !removedOrderIds.has(w.order_id));
        db.parts = db.parts.filter((p) => !removedOrderIds.has(p.order_id));
        db.photos = db.photos.filter((ph) => !removedOrderIds.has(ph.order_id));
        saveDb(db);
        return { ok: true };
      }
      const v = db.vehicles[idx];
      if (method === "PUT") {
        Object.assign(v, {
          plate: formatPlate(body.plate || v.plate),
          plate_normalized: normPlate(body.plate || v.plate),
          make_model: body.make_model ?? v.make_model,
          last_name: body.last_name ?? v.last_name,
          first_name: body.first_name ?? v.first_name,
          phone: body.phone ?? v.phone,
          vin: (body.vin ?? v.vin).toUpperCase(),
          next_visit_notes: body.next_visit_notes ?? v.next_visit_notes,
        });
        saveDb(db);
      }
      const cid = v.client_id || v.id;
      return {
        ...v,
        client_id: cid,
        other_vehicles: db.vehicles.filter((x) => (x.client_id || x.id) === cid && x.id !== vid),
        orders: db.orders.filter((o) => o.vehicle_id === vid).map((o) => enrichOrder(db, o)),
      };
    }

    if (path === "/api/orders" && method === "GET") {
      const date = qs.get("date");
      const dateFrom = qs.get("from");
      const dateTo = qs.get("to");
      const status = qs.get("status");
      return db.orders
        .filter((o) => {
          if (date && o.scheduled_date !== date) return false;
          if (dateFrom && o.scheduled_date < dateFrom) return false;
          if (dateTo && o.scheduled_date > dateTo) return false;
          if (status === "active" && o.status === "completed") return false;
          if (status === "unpaid" && !(o.status === "completed" && o.payment_status === "unpaid")) return false;
          if (status && !["all", "active", "unpaid"].includes(status) && o.status !== status) return false;
          return true;
        })
        .sort((a, b) => (a.scheduled_date + a.scheduled_time).localeCompare(b.scheduled_date + b.scheduled_time))
        .map((o) => enrichOrder(db, o));
    }

    if (path === "/api/orders" && method === "POST") {
      const plateRaw = formatPlate(body.plate);
      if (!plateRaw) throw new Error("Auto registreerimisnumber on kohustuslik");
      const pNorm = normPlate(plateRaw);
      let v = db.vehicles.find((x) => x.plate_normalized === pNorm);
      if (!v) {
        v = {
          id: db.nextIds.vehicle++,
          plate: plateRaw,
          plate_normalized: pNorm,
          make_model: body.make_model || "",
          vin: (body.vin || "").toUpperCase(),
          last_name: body.last_name || "",
          first_name: body.first_name || "",
          phone: body.phone || "",
          next_visit_notes: "",
        };
        db.vehicles.push(v);
      }
      const order = {
        id: db.nextIds.order++,
        vehicle_id: v.id,
        scheduled_date: body.scheduled_date || todayIso(),
        scheduled_time: body.scheduled_time || "09:00",
        duration_hours: Math.max(1, Math.min(12, Number(body.duration_hours || 1))),
        master_role: body.master_role || "worker",
        status: body.status || "scheduled",
        mileage: body.mileage ? Number(body.mileage) : null,
        complaint: body.complaint || "",
        payment_method: "",
        payment_status: "paid",
      };
      if (order.status === "on_lift") {
        const busy = db.orders.find((x) => x.status === "on_lift");
        if (busy) {
          const bv = db.vehicles.find((x) => x.id === busy.vehicle_id);
          throw fail(`Tõstukil on juba auto ${bv ? bv.plate : ""}! Võta see enne tõstukilt maha ("Pausile" või "Valmis").`, 400);
        }
      }
      db.orders.push(order);
      for (const w of Array.isArray(body.works) ? body.works : []) {
        db.works.push({
          id: db.nextIds.work++, order_id: order.id, title: w.title, price: Number(w.price || 0),
          master_role: w.master_role || order.master_role, done: w.done ? 1 : 0,
        });
      }
      saveDb(db);
      return enrichOrder(db, order);
    }

    const checkoutMatch = path.match(/^\/api\/orders\/(\d+)\/checkout$/);
    if (checkoutMatch && method === "POST") {
      const o = db.orders.find((x) => x.id === Number(checkoutMatch[1]));
      if (!o) throw fail("Tellimust ei leitud", 404);
      if (o.status === "completed" && o.payment_status === "paid") throw fail("Tellimus on juba väljastatud ja makstud", 400);
      const current = db.works.filter((w) => w.order_id === o.id).reduce((s, w) => s + Number(w.price || 0), 0);
      const diff = Math.round((Number(body.works_amount || 0) - current) * 100) / 100;
      if (Math.abs(diff) >= 0.01) {
        db.works.push({
          id: db.nextIds.work++, order_id: o.id, title: body.adjustment_title || "Korrektuur", price: diff,
          master_role: body.master_role || o.master_role, done: 1,
        });
      }
      o.status = "completed";
      o.payment_method = body.payment_method;
      o.payment_status = body.payment_method === "debt" ? "unpaid" : "paid";
      saveDb(db);
      return enrichOrder(db, o);
    }

    const parts = path.split("/").filter(Boolean);
    if (parts[0] === "api" && parts[1] === "orders" && parts.length === 3) {
      const oid = Number(parts[2]);
      const idx = db.orders.findIndex((o) => o.id === oid);
      if (idx < 0) throw new Error("Tellimust ei leitud");
      if (method === "GET") return enrichOrder(db, db.orders[idx]);
      if (method === "PUT") {
        const o = db.orders[idx];
        const nextStatus = body.status ?? o.status;
        if (nextStatus === "on_lift" && o.status !== "on_lift") {
          const busy = db.orders.find((x) => x.status === "on_lift" && x.id !== o.id);
          if (busy) {
            const bv = db.vehicles.find((x) => x.id === busy.vehicle_id);
            throw fail(`Tõstukil on juba auto ${bv ? bv.plate : ""}! Võta see enne tõstukilt maha ("Pausile" või "Valmis").`, 400);
          }
        }
        Object.assign(o, {
          status: body.status ?? o.status,
          master_role: body.master_role ?? o.master_role,
          scheduled_date: body.scheduled_date ?? o.scheduled_date,
          scheduled_time: body.scheduled_time ?? o.scheduled_time,
          duration_hours: body.duration_hours !== undefined ? Math.max(1, Math.min(12, Number(body.duration_hours || 1))) : (o.duration_hours || 1),
          mileage: body.mileage !== undefined ? (body.mileage ? Number(body.mileage) : null) : o.mileage,
          complaint: body.complaint ?? o.complaint,
          payment_method: body.payment_method ?? o.payment_method,
          payment_status:
            body.payment_status ??
            (body.payment_method !== undefined ? (body.payment_method === "debt" ? "unpaid" : "paid") : o.payment_status),
        });
        if (body.next_visit_notes !== undefined) {
          const v = db.vehicles.find((x) => x.id === o.vehicle_id);
          if (v) v.next_visit_notes = body.next_visit_notes;
        }
        saveDb(db);
        return enrichOrder(db, o);
      }
      if (method === "DELETE") {
        db.orders.splice(idx, 1);
        saveDb(db);
        return { ok: true };
      }
    }

    if (parts[0] === "api" && parts[1] === "orders" && parts.length === 4) {
      const oid = Number(parts[2]);
      if (parts[3] === "works" && method === "POST") {
        const w = { id: db.nextIds.work++, order_id: oid, title: body.title, price: Number(body.price || 0), master_role: body.master_role || "worker", done: body.done ? 1 : 0 };
        db.works.push(w);
        saveDb(db);
        return w;
      }
      if (parts[3] === "parts" && method === "POST") {
        const p = { id: db.nextIds.part++, order_id: oid, name: body.name, article: body.article || "", qty: Number(body.qty || 1), cost_price: Number(body.cost_price || 0), sell_price: Number(body.sell_price || 0), status: body.status || "to_order" };
        db.parts.push(p);
        saveDb(db);
        return p;
      }
      if (parts[3] === "photos" && method === "POST") {
        const ph = { id: db.nextIds.photo++, order_id: oid, filename: "", data_url: body.data_url || "" };
        db.photos.push(ph);
        saveDb(db);
        return ph;
      }
    }

    if (parts[0] === "api" && parts[1] === "works" && parts.length === 3) {
      const wid = Number(parts[2]);
      const idx = db.works.findIndex((w) => w.id === wid);
      if (idx < 0) return { ok: true };
      if (method === "PUT") {
        Object.assign(db.works[idx], { ...body, done: body.done !== undefined ? (body.done ? 1 : 0) : db.works[idx].done });
        saveDb(db);
        return db.works[idx];
      }
      if (method === "DELETE") {
        db.works.splice(idx, 1);
        saveDb(db);
        return { ok: true };
      }
    }

    if (parts[0] === "api" && parts[1] === "parts" && parts.length === 3) {
      const pid = Number(parts[2]);
      const idx = db.parts.findIndex((p) => p.id === pid);
      if (idx < 0) return { ok: true };
      if (method === "PUT") {
        Object.assign(db.parts[idx], body);
        saveDb(db);
        return db.parts[idx];
      }
      if (method === "DELETE") {
        db.parts.splice(idx, 1);
        saveDb(db);
        return { ok: true };
      }
    }

    if (parts[0] === "api" && parts[1] === "photos" && parts.length === 3 && method === "DELETE") {
      const pid = Number(parts[2]);
      db.photos = db.photos.filter((x) => x.id !== pid);
      saveDb(db);
      return { ok: true };
    }

    if (path === "/api/parts" && method === "GET") {
      const status = qs.get("status");
      return db.parts
        .map((p) => {
          const o = db.orders.find((x) => x.id === p.order_id);
          const v = o ? db.vehicles.find((x) => x.id === o.vehicle_id) : null;
          return o && v && o.status !== "completed" ? { ...p, plate: v.plate, make_model: v.make_model, vin: v.vin } : null;
        })
        .filter((p) => p && (!status || status === "all" || p.status === status));
    }

    if (path === "/api/reports" && method === "GET") {
      const from = qs.get("from") || todayIso();
      const to = qs.get("to") || todayIso();
      const orders = db.orders.filter((o) => o.scheduled_date >= from && o.scheduled_date <= to);
      const ids = new Set(orders.map((o) => o.id));
      const unpaidIds = new Set(orders.filter((o) => o.status === "completed" && o.payment_status === "unpaid").map((o) => o.id));
      const pct = Number(db.settings.worker_percent || 40);
      let worker_works_sum = 0, owner_works_sum = 0, worker_works_count = 0, owner_works_count = 0, parts_cost = 0, parts_sell = 0, unpaid_total = 0;

      for (const w of db.works) {
        if (!ids.has(w.order_id)) continue;
        const price = Number(w.price || 0);
        if (unpaidIds.has(w.order_id)) unpaid_total += price;
        if (w.master_role === "worker") { worker_works_sum += price; worker_works_count++; }
        else { owner_works_sum += price; owner_works_count++; }
      }
      for (const p of db.parts) {
        if (!ids.has(p.order_id)) continue;
        const qty = Number(p.qty || 1);
        const sell = Number(p.sell_price || 0) * qty;
        parts_cost += Number(p.cost_price || 0) * qty;
        parts_sell += sell;
        if (unpaidIds.has(p.order_id)) unpaid_total += sell;
      }
      const worker_payout = Math.round(worker_works_sum * (pct / 100) * 100) / 100;
      const works_total = worker_works_sum + owner_works_sum;
      const parts_profit = parts_sell - parts_cost;
      return {
        orders_total: orders.length,
        orders_completed: orders.filter((o) => o.status === "completed").length,
        worker_percent: pct,
        worker_works_sum,
        worker_works_count,
        worker_payout,
        owner_works_sum,
        owner_works_count,
        works_total,
        parts_cost,
        parts_sell,
        parts_profit,
        total_revenue: works_total + parts_sell,
        owner_net: works_total - worker_payout + parts_profit,
        unpaid_total,
      };
    }

    if (path === "/api/stats" && method === "GET") {
      const days = Number(qs.get("days") || 14);
      const now = new Date();
      const addDays = (d) => {
        const dt = new Date(now);
        dt.setDate(dt.getDate() + d);
        return dt.toISOString().slice(0, 10);
      };
      const dateFrom = days > 0 ? addDays(-(days - 1)) : "0000-01-01";
      const orders = db.orders.filter((o) => o.scheduled_date >= dateFrom);
      const ids = new Set(orders.map((o) => o.id));
      const unpaidIds = new Set(orders.filter((o) => o.status === "completed" && o.payment_status === "unpaid").map((o) => o.id));
      const pct = Number(db.settings.worker_percent || 40);
      const chartDays = days > 0 ? Math.min(days, 14) : 14;
      const byDay = {};
      for (let i = chartDays - 1; i >= 0; i--) {
        const dIso = addDays(-i);
        byDay[dIso] = { date: dIso, orders: 0, revenue: 0 };
      }
      const orderToDay = {};
      for (const o of orders) {
        orderToDay[o.id] = o.scheduled_date;
        if (byDay[o.scheduled_date]) byDay[o.scheduled_date].orders++;
      }
      let worker_works = 0, owner_works = 0, parts_cost = 0, parts_sell = 0, unpaid_total = 0;
      const workStats = {};
      for (const w of db.works) {
        if (!ids.has(w.order_id)) continue;
        const price = Number(w.price || 0);
        const dIso = orderToDay[w.order_id];
        if (byDay[dIso]) byDay[dIso].revenue += price;
        if (unpaidIds.has(w.order_id)) unpaid_total += price;
        if (w.master_role === "worker") worker_works += price;
        else owner_works += price;
        if (!workStats[w.title]) workStats[w.title] = { title: w.title, count: 0, sum: 0 };
        workStats[w.title].count++;
        workStats[w.title].sum += price;
      }
      for (const p of db.parts) {
        if (!ids.has(p.order_id)) continue;
        const qty = Number(p.qty || 1);
        const sell = Number(p.sell_price || 0) * qty;
        parts_cost += Number(p.cost_price || 0) * qty;
        parts_sell += sell;
        const dIso = orderToDay[p.order_id];
        if (byDay[dIso]) byDay[dIso].revenue += sell;
        if (unpaidIds.has(p.order_id)) unpaid_total += sell;
      }
      const works_total = worker_works + owner_works;
      const total_revenue = works_total + parts_sell;
      const worker_payout = Math.round(worker_works * (pct / 100) * 100) / 100;
      const owner_net = works_total - worker_payout + (parts_sell - parts_cost);
      const top_works = Object.values(workStats).sort((a, b) => b.count - a.count || b.sum - a.sum).slice(0, 5);
      return {
        orders_total: orders.length,
        orders_completed: orders.filter((o) => o.status === "completed").length,
        total_revenue,
        avg_check: orders.length ? Math.round((total_revenue / orders.length) * 100) / 100 : 0,
        owner_net,
        unpaid_total,
        daily: Object.values(byDay),
        top_works,
      };
    }

    return {};
  };
})();
