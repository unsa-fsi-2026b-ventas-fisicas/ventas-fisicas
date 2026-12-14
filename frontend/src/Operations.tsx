import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  ArrowRight,
  Banknote,
  CalendarDays,
  Check,
  FileText,
  Printer,
  X,
} from "lucide-react";
import {
  api,
  fechaHora,
  hoy,
  mensaje,
  sol,
  type Session,
  type Shift,
  type Shifts,
  type Sale,
} from "./api";

export function ShiftPage({
  sesion,
  turnos,
  actualizar,
  soloApertura = false,
}: {
  sesion: Session;
  turnos: Shifts;
  actualizar: () => Promise<void>;
  soloApertura?: boolean;
}) {
  const [monto, setMonto] = useState(""),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  const actual = turnos.actual,
    ajeno = actual && sesion.usuario !== actual.operador;
  async function guardar(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      if (actual)
        await api("turnos/cerrar/", { turno: actual.id, contado: monto });
      else await api("turnos/", { fondo: monto });
      setMonto("");
      await actualizar();
    } catch (e) {
      setError(mensaje(e));
      await actualizar();
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="operations">
      <section className="panel shift">
        <div className="panel-title">
          <div className="section-icon">
            <Banknote />
          </div>
          <h2>{actual ? "Turno en curso" : "Apertura de caja"}</h2>
        </div>
        <p className="lead">
          {actual
            ? "Abierto por " +
              actual.operador +
              " el " +
              fechaHora(actual.apertura) +
              "."
            : "Cuenta el efectivo inicial antes de registrar la primera venta del turno."}
        </p>
        {actual && (
          <div className="metric-grid">
            {[
              ["Fondo inicial", sol(actual.fondo)],
              ["Ventas en efectivo", sol(actual.efectivo)],
              ["Ventas con tarjeta", sol(actual.tarjeta)],
              ["Efectivo esperado", sol(actual.esperado)],
            ].map(([k, v]) => (
              <div key={k}>
                <span>{k}</span>
                <b>{v}</b>
              </div>
            ))}
          </div>
        )}
        {ajeno ? (
          <p className="alert">
            El turno pertenece a {actual.operador}. Ese cajero debe cerrarlo
            antes de abrir otro.
          </p>
        ) : (
          <form onSubmit={guardar} className="shift-form">
            <label>
              {actual
                ? "Efectivo contado al cierre (S/)"
                : "Fondo inicial (S/)"}
              <input
                type="number"
                step="0.01"
                min="0"
                max="9999999999.99"
                required
                value={monto}
                placeholder="0.00"
                onChange={(e) => setMonto(e.target.value)}
              />
            </label>
            {actual && monto !== "" && (
              <p className="change">
                Diferencia prevista{" "}
                <b>{sol(Number(monto) - Number(actual.esperado))}</b>
              </p>
            )}
            {error && (
              <p role="alert" className="alert">
                {error}
              </p>
            )}
            <button className="primary" disabled={busy}>
              {actual ? "Confirmar cierre" : "Abrir turno"}
              <ArrowRight size={17} />
            </button>
          </form>
        )}
      </section>
      {!soloApertura && (
        <section className="panel">
          <div className="panel-title">
            <div className="section-icon">
              <CalendarDays />
            </div>
            <h2>Últimos cierres</h2>
          </div>
          {!turnos.anteriores.length ? (
            <p className="empty">Aún no hay turnos cerrados.</p>
          ) : (
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    <th>Turno</th>
                    <th>Cajero</th>
                    <th>Cierre</th>
                    <th>Esperado</th>
                    <th>Contado</th>
                    <th>Diferencia</th>
                  </tr>
                </thead>
                <tbody>
                  {turnos.anteriores.map((t) => (
                    <tr key={t.id}>
                      <td>#{t.id}</td>
                      <td>{t.operador}</td>
                      <td>{fechaHora(t.cierre!)}</td>
                      <td>{sol(t.esperado)}</td>
                      <td>{sol(t.contado!)}</td>
                      <td>{sol(t.diferencia!)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
    </div>
  );
}

export function HistoryPage({
  version,
  ver,
}: {
  version: number;
  ver: (v: Sale) => void;
}) {
  const [fecha, setFecha] = useState(hoy),
    [pagina, setPagina] = useState(1),
    [ventas, setVentas] = useState<Sale[]>([]);
  const [busy, setBusy] = useState(true),
    [error, setError] = useState(""),
    [intento, setIntento] = useState(0);
  useEffect(() => {
    let vigente = true;
    setBusy(true);
    setError("");
    api<Sale[]>(
      "ventas/?" + new URLSearchParams({ fecha, pagina: String(pagina) }),
    )
      .then((v) => {
        if (vigente) setVentas(v);
      })
      .catch((e) => {
        if (vigente) setError(mensaje(e));
      })
      .finally(() => {
        if (vigente) setBusy(false);
      });
    return () => {
      vigente = false;
    };
  }, [fecha, pagina, version, intento]);
  return (
    <section className="panel">
      <div className="history-head">
        <div className="panel-title">
          <div className="section-icon">
            <FileText />
          </div>
          <h2>Tickets emitidos</h2>
        </div>
        <label>
          Fecha de venta
          <input
            type="date"
            value={fecha}
            onChange={(e) => {
              setFecha(e.target.value);
              setPagina(1);
            }}
          />
        </label>
      </div>
      {error ? (
        <p role="alert" className="alert">
          {error}{" "}
          <button onClick={() => setIntento((x) => x + 1)}>Reintentar</button>
        </p>
      ) : busy ? (
        <p className="empty">Cargando ventas…</p>
      ) : ventas.length ? (
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>Ticket</th>
                <th>Fecha y hora</th>
                <th>Cliente</th>
                <th>Medio</th>
                <th>Estado</th>
                <th>Total</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {ventas.map((v) => (
                <tr key={v.id}>
                  <td className="code">{v.ticket}</td>
                  <td>{fechaHora(v.fecha)}</td>
                  <td>{v.cliente}</td>
                  <td>{v.medio || "—"}</td>
                  <td>
                    <span
                      className={
                        "pill " + (v.estado === "PAGADA" ? "paid" : "")
                      }
                    >
                      {v.estado}
                    </span>
                  </td>
                  <td>
                    <b>{sol(v.total)}</b>
                  </td>
                  <td>
                    <button className="link" onClick={() => ver(v)}>
                      Ver ticket
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="empty">No hay ventas para esta consulta.</p>
      )}
      <div className="pager">
        <button
          disabled={pagina === 1 || busy}
          onClick={() => setPagina((p) => p - 1)}
        >
          Anterior
        </button>
        <span>Página {pagina}</span>
        <button
          disabled={ventas.length < 30 || busy}
          onClick={() => setPagina((p) => p + 1)}
        >
          Siguiente
        </button>
      </div>
    </section>
  );
}

export function Receipt({
  venta: v,
  sesion,
  turno,
  cerrar,
  cambiar,
}: {
  venta: Sale;
  sesion: Session;
  turno: Shift | null;
  cerrar: () => void;
  cambiar: (v: Sale) => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [anula, setAnula] = useState(false),
    [motivo, setMotivo] = useState(""),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);
  async function confirmar(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      cambiar(await api<Sale>("ventas/" + v.id + "/anular/", { motivo }));
      setAnula(false);
    } catch (e) {
      setError(mensaje(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <dialog
      ref={ref}
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) cerrar();
      }}
      className="receipt-modal"
      aria-labelledby="ticket-name"
    >
      <div className="modal-head">
        <h2 id="ticket-name">Ticket de venta</h2>
        <button
          aria-label="Cerrar ticket"
          className="icon"
          disabled={busy}
          onClick={cerrar}
        >
          <X size={19} />
        </button>
      </div>
      <div className="receipt-paper">
        <div className="stamp">
          {v.estado === "PAGADA" ? <Check /> : <FileText />}
        </div>
        <p className="receipt-shop">{sesion.empresa}</p>
        <h3>{v.ticket}</h3>
        <p className="receipt-date">
          {fechaHora(v.fecha)} · {sesion.caja}
        </p>
        <div className="receipt-meta">
          <p>
            <span>Estado</span>
            <b>{v.estado}</b>
          </p>
          <p>
            <span>Cajero</span>
            <b>{v.operador || "Histórico"}</b>
          </p>
          <p>
            <span>Cliente</span>
            <b>{v.cliente}</b>
          </p>
          {v.cliente_ref && (
            <p>
              <span>Referencia</span>
              <b>{v.cliente_ref}</b>
            </p>
          )}
        </div>
        <div className="receipt-lines">
          {v.items.map((l, i) => (
            <div key={i}>
              <span>
                <b>{l.descripcion}</b>
                <small>
                  {l.cantidad} × {sol(l.precio_unitario)}
                </small>
              </span>
              <b>{sol(l.importe)}</b>
            </div>
          ))}
        </div>
        <div className="totals">
          <p>
            <span>Subtotal</span>
            <b>{sol(v.subtotal)}</b>
          </p>
          <p>
            <span>IGV</span>
            <b>{sol(v.igv)}</b>
          </p>
          <div className="grand">
            <span>Total</span>
            <b>{sol(v.total)}</b>
          </div>
        </div>
        <div className="receipt-meta">
          <p>
            <span>Medio de pago</span>
            <b>{v.medio || "Sin registrar"}</b>
          </p>
          {v.recibido !== null && (
            <p>
              <span>Recibido</span>
              <b>{sol(v.recibido)}</b>
            </p>
          )}
          {v.vuelto !== null && (
            <p>
              <span>Vuelto</span>
              <b>{sol(v.vuelto)}</b>
            </p>
          )}
          {v.referencia && (
            <p>
              <span>Ref. simulada</span>
              <b className="wrap">{v.referencia}</b>
            </p>
          )}
          {v.solicitar_despacho && (
            <p>
              <span>Despacho {v.despacho.toLowerCase()}</span>
              <b>{v.direccion}</b>
            </p>
          )}
          {v.motivo_anulacion && (
            <p>
              <span>Motivo de anulación</span>
              <b>{v.motivo_anulacion}</b>
            </p>
          )}
        </div>
        <p className="receipt-foot">
          Ticket interno de venta presencial · Uso académico
        </p>
      </div>
      <div className="receipt-actions">
        <button className="primary" onClick={() => window.print()}>
          <Printer size={16} />
          Imprimir ticket
        </button>
        {v.estado === "PAGADA" &&
          turno?.id === v.turno &&
          turno?.operador === sesion.usuario && (
            <button className="link danger" onClick={() => setAnula((a) => !a)}>
              Anular venta
            </button>
          )}
      </div>
      {anula && (
        <form onSubmit={confirmar} className="void-form">
          <p>
            La anulación devuelve las unidades al inventario y
            descuenta el cobro del turno.
          </p>
          <label>
            Motivo
            <input
              required
              minLength={3}
              maxLength={180}
              value={motivo}
              onChange={(e) => setMotivo(e.target.value)}
            />
          </label>
          <button className="secondary" disabled={busy}>
            Confirmar anulación
          </button>
        </form>
      )}
      {error && (
        <p className="alert" role="alert">
          {error}
        </p>
      )}
    </dialog>
  );
}
