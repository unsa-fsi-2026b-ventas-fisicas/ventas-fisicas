import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  Banknote,
  Barcode,
  Check,
  ChevronRight,
  CreditCard,
  Minus,
  Plus,
  ReceiptText,
  Search,
  Trash2,
} from "lucide-react";
import {
  api,
  ErrorAPI,
  mensaje,
  sol,
  type Session,
  type Shift,
  type Article,
  type Sale,
} from "./api";

type Cart = Record<string, number>;
type Draft = {
  cart: Cart;
  cliente: string;
  referencia: string;
  entrega: boolean;
  direccion: string;
  medio: "EFECTIVO" | "TARJETA";
  efectivo: string;
  aprobada: boolean;
};
type Payload = {
  turno: number;
  clave: string;
  total_esperado: string;
  items: { articulo_codigo: string; cantidad: number }[];
  cliente: string;
  cliente_ref: string;
  solicitar_despacho: boolean;
  direccion: string;
  medio: string;
  recibido: string;
  tarjeta_aprobada: boolean;
};
const blanco: Draft = {
  cart: {},
  cliente: "",
  referencia: "",
  entrega: false,
  direccion: "",
  medio: "EFECTIVO",
  efectivo: "",
  aprobada: true,
};
function recuperar<T>(key: string, valor: T): T {
  try {
    return JSON.parse(sessionStorage.getItem(key) || "null") ?? valor;
  } catch {
    return valor;
  }
}
export function Register({
  sesion,
  turno,
  articulos,
  actualizar,
  emitir,
}: {
  sesion: Session;
  turno: Shift;
  articulos: Article[];
  actualizar: () => Promise<void>;
  emitir: (v: Sale) => void;
}) {
  const key =
    "caja-v1:" + sesion.caja_id + ":" + sesion.usuario + ":" + turno.id;
  const [d, setD] = useState<Draft>(() => recuperar(key, blanco));
  const [pendiente, setPendiente] = useState<Payload | null>(() =>
    recuperar(key + ":envio", null),
  );
  const [busqueda, setBusqueda] = useState(""),
    [categoria, setCategoria] = useState("Todos");
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  const scanner = useRef<HTMLInputElement>(null),
    candado = useRef(false);
  useEffect(() => {
    sessionStorage.setItem(key, JSON.stringify(d));
  }, [key, d]);
  useEffect(() => {
    const enfocar = (evento: KeyboardEvent) => {
      if (evento.key === "F2" && !document.querySelector("dialog[open]")) {
        evento.preventDefault();
        scanner.current?.focus();
        scanner.current?.select();
      }
    };
    window.addEventListener("keydown", enfocar);
    return () => window.removeEventListener("keydown", enfocar);
  }, []);
  const editar = (c: Partial<Draft>) => setD((prev) => ({ ...prev, ...c }));
  const lineas = Object.entries(d.cart)
    .map(([codigo, cantidad]) => ({
      a: articulos.find((x) => x.codigo === codigo),
      cantidad,
    }))
    .filter((l): l is { a: Article; cantidad: number } => Boolean(l.a));
  const unidades = lineas.reduce((n, l) => n + l.cantidad, 0);
  const subtotal = lineas.reduce(
    (n, l) => n + Math.round(Number(l.a.precio) * 100) * l.cantidad,
    0,
  );
  const igv = Math.round((subtotal * 18) / 100),
    total = (subtotal + igv) / 100;
  const familias = ["Todos", ...new Set(articulos.map((a) => a.familia))];
  const q = busqueda.trim().toLocaleLowerCase("es");
  const visibles = articulos.filter(
    (a) =>
      (categoria === "Todos" || categoria === a.familia) &&
      [a.descripcion, a.codigo, a.barras].some((t) =>
        t.toLowerCase().includes(q),
      ),
  );
  function cantidad(a: Article, n: number) {
    if (n > a.disponible && n > (d.cart[a.codigo] || 0)) {
      setError(
        "Solo quedan " + a.disponible + " unidades de " + a.descripcion + ".",
      );
      return;
    }
    const cart = { ...d.cart };
    if (n <= 0) delete cart[a.codigo];
    else cart[a.codigo] = n;
    editar({ cart });
    setError("");
  }
  function escanear(e: FormEvent) {
    e.preventDefault();
    if (!q) return;
    const a =
      articulos.find((a) => [a.codigo.toLowerCase(), a.barras].includes(q)) ||
      (visibles.length === 1 ? visibles[0] : undefined);
    if (a) {
      cantidad(a, (d.cart[a.codigo] || 0) + 1);
      setBusqueda("");
    } else
      setError(
        "Selecciona un resultado o ingresa el código completo del artículo.",
      );
  }
  async function cobrar(e: FormEvent) {
    e.preventDefault();
    if (candado.current) return;
    if (
      !pendiente &&
      (!unidades || (d.medio === "EFECTIVO" && Number(d.efectivo) < total))
    ) {
      setError("Revisa los artículos y el monto recibido.");
      return;
    }
    const body: Payload = pendiente ?? {
      turno: turno.id,
      clave: crypto.randomUUID(),
      total_esperado: total.toFixed(2),
      cliente: d.cliente.trim() || "Cliente de mostrador",
      cliente_ref: d.referencia.trim(),
      solicitar_despacho: d.entrega,
      direccion: d.entrega ? d.direccion.trim() : "",
      medio: d.medio,
      recibido:
        d.medio === "EFECTIVO"
          ? Number(d.efectivo).toFixed(2)
          : total.toFixed(2),
      tarjeta_aprobada: d.medio === "EFECTIVO" || d.aprobada,
      items: lineas.map((l) => ({
        articulo_codigo: l.a.codigo,
        cantidad: l.cantidad,
      })),
    };
    candado.current = true;
    setBusy(true);
    setError("");
    setPendiente(body);
    sessionStorage.setItem(key + ":envio", JSON.stringify(body));
    try {
      const venta = await api<Sale>("ventas/", body);
      sessionStorage.removeItem(key + ":envio");
      sessionStorage.removeItem(key);
      setPendiente(null);
      setD({ ...blanco, cart: {} });
      emitir(venta);
      await actualizar();
      setBusqueda("");
    } catch (e) {
      if (e instanceof ErrorAPI && e.status < 500) {
        sessionStorage.removeItem(key + ":envio");
        setPendiente(null);
        setError(mensaje(e));
        await actualizar();
      } else
        setError(
          "No se pudo confirmar el resultado. Reintenta el mismo cobro para recuperar su ticket. " +
            mensaje(e),
        );
    } finally {
      setBusy(false);
      candado.current = false;
    }
  }
  const bloqueado = busy || !!pendiente;
  return (
    <>
      <div className="register-grid">
        <section className="panel catalog">
          <div className="panel-title">
            <div className="section-icon">
              <Barcode />
            </div>
            <h2>Artículos</h2>
            <span className="muted right">{articulos.length} referencias</span>
          </div>
          <form className="searchbox" onSubmit={escanear}>
            <Search size={18} />
            <input
              aria-label="Buscar o escanear artículo"
              ref={scanner}
              autoFocus
              placeholder="Escanear código o buscar artículo"
              value={busqueda}
              disabled={bloqueado}
              onChange={(e) => setBusqueda(e.target.value)}
            />
            <kbd title="Enfocar el lector">F2</kbd>
          </form>
          <div className="filters" aria-label="Familias de artículos">
            {familias.map((f) => (
              <button
                type="button"
                key={f}
                aria-pressed={categoria === f}
                onClick={() => setCategoria(f)}
              >
                {f}
              </button>
            ))}
          </div>
          <div className="list-head">
            <span>Artículo</span>
            <span>Stock</span>
            <span>P. unitario</span>
            <span />
          </div>
          {visibles.map((a) => (
            <button
              key={a.codigo}
              aria-label={"Agregar " + a.descripcion}
              disabled={bloqueado || a.disponible === 0}
              className="article"
              onClick={() => cantidad(a, (d.cart[a.codigo] || 0) + 1)}
            >
              <span>
                <strong>{a.descripcion}</strong>
                <small>{a.codigo}</small>
              </span>
              <span className={a.disponible < 3 ? "low" : ""}>
                {a.disponible}
              </span>
              <b>{sol(a.precio)}</b>
              <span className="add">
                <Plus size={16} />
              </span>
            </button>
          ))}
          {!visibles.length && (
            <p className="empty">Ningún artículo coincide con la búsqueda.</p>
          )}
        </section>
        <section className="panel basket">
          <div className="panel-title">
            <div className="section-icon">
              <ReceiptText />
            </div>
            <h2>Venta actual</h2>
            <span className="counter right">{unidades} uds.</span>
          </div>
          {!lineas.length ? (
            <div className="empty-basket">
              <Barcode size={34} />
              <strong>Ticket vacío</strong>
              <span>Escanea o selecciona un artículo.</span>
            </div>
          ) : (
            <div className="lines">
              {lineas.map(({ a, cantidad: n }) => (
                <div className="line" key={a.codigo}>
                  <div className="line-name">
                    <b>{a.descripcion}</b>
                    <strong>{sol(Number(a.precio) * n)}</strong>
                  </div>
                  <div className="line-controls">
                    <div className="stepper">
                      <button
                        aria-label={"Restar " + a.descripcion}
                        disabled={bloqueado}
                        onClick={() => cantidad(a, n - 1)}
                      >
                        <Minus size={13} />
                      </button>
                      <span>{n}</span>
                      <button
                        aria-label={"Sumar " + a.descripcion}
                        disabled={bloqueado}
                        onClick={() => cantidad(a, n + 1)}
                      >
                        <Plus size={13} />
                      </button>
                    </div>
                    <small>× {sol(a.precio)}</small>
                    <button
                      className="remove"
                      disabled={bloqueado}
                      aria-label={"Quitar " + a.descripcion}
                      onClick={() => cantidad(a, 0)}
                    >
                      <Trash2 size={14} />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
          <form onSubmit={cobrar}>
            <fieldset disabled={bloqueado}>
              <details className="customer" open={d.entrega || undefined}>
                <summary>
                  Cliente y entrega <ChevronRight size={16} />
                </summary>
                <label>
                  Nombre del cliente
                  <input
                    value={d.cliente}
                    maxLength={120}
                    required={d.entrega}
                    placeholder="Cliente de mostrador"
                    onChange={(e) => editar({ cliente: e.target.value })}
                  />
                </label>
                <label>
                  Referencia del cliente (opcional)
                  <input
                    value={d.referencia}
                    maxLength={40}
                    onChange={(e) => editar({ referencia: e.target.value })}
                  />
                </label>
                <label className="check">
                  <input
                    type="checkbox"
                    checked={d.entrega}
                    onChange={(e) => editar({ entrega: e.target.checked })}
                  />
                  Solicitar entrega a domicilio
                </label>
                {d.entrega && (
                  <label>
                    Dirección de entrega
                    <input
                      required
                      maxLength={220}
                      value={d.direccion}
                      onChange={(e) => editar({ direccion: e.target.value })}
                    />
                  </label>
                )}
              </details>
              <div className="totals">
                <p>
                  <span>Subtotal</span>
                  <b>{sol(subtotal / 100)}</b>
                </p>
                <p>
                  <span>IGV (18 %)</span>
                  <b>{sol(igv / 100)}</b>
                </p>
                <div className="grand">
                  <span>Total</span>
                  <b>{sol(total)}</b>
                </div>
              </div>
              <label>Medio de pago</label>
              <div className="choice">
                {(["EFECTIVO", "TARJETA"] as const).map((m) => (
                  <button
                    type="button"
                    aria-pressed={d.medio === m}
                    key={m}
                    onClick={() => editar({ medio: m })}
                  >
                    {m === "EFECTIVO" ? (
                      <Banknote size={17} />
                    ) : (
                      <CreditCard size={17} />
                    )}{" "}
                    {m === "EFECTIVO" ? "Efectivo" : "Tarjeta demo"}
                  </button>
                ))}
              </div>
              {d.medio === "EFECTIVO" ? (
                <>
                  <label>
                    Monto recibido (S/)
                    <input
                      type="number"
                      step="0.01"
                      min={total}
                      max="9999999999.99"
                      required
                      placeholder="0.00"
                      value={d.efectivo}
                      onChange={(e) => editar({ efectivo: e.target.value })}
                    />
                  </label>
                  <div className="change">
                    <span>Vuelto</span>
                    <b>{sol(Math.max(0, Number(d.efectivo) - total))}</b>
                  </div>
                </>
              ) : (
                <label>
                  Resultado del POS simulado
                  <select
                    value={d.aprobada ? "si" : "no"}
                    onChange={(e) =>
                      editar({ aprobada: e.target.value === "si" })
                    }
                  >
                    <option value="si">Operación aprobada</option>
                    <option value="no">Operación rechazada</option>
                  </select>
                </label>
              )}
            </fieldset>
            {error && (
              <p className="alert" role="alert">
                {error}
              </p>
            )}
            <button
              className="primary wide"
              disabled={busy || (!pendiente && !unidades)}
            >
              <Check size={18} />
              {busy
                ? "Registrando…"
                : pendiente
                  ? "Reintentar el mismo cobro"
                  : "Cobrar " + sol(total)}
            </button>
          </form>
        </section>
      </div>
    </>
  );
}
