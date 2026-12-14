import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  ArrowRight,
  Banknote,
  CircleUserRound,
  History,
  LogOut,
  Monitor,
  Store,
} from "lucide-react";
import {
  api,
  mensaje,
  type Session,
  type Article,
  type Shifts,
  type Sale,
} from "./api";
import { Register } from "./Register";
import { HistoryPage, Receipt, ShiftPage } from "./Operations";

function Brand() {
  return (
    <div className="brand">
      <span className="brand-icon">
        <Store size={24} />
      </span>
      <div>
        <b>Mostrador</b>
        <small>Ventas físicas</small>
      </div>
    </div>
  );
}

function Login({ onLogin }: { onLogin: (s: Session) => void }) {
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function entrar(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError("");
    const form = new FormData(e.currentTarget);
    try {
      onLogin(
        await api<Session>("sesion/entrar/", {
          usuario: form.get("usuario"),
          clave: form.get("clave"),
        }),
      );
    } catch (e) {
      setError(mensaje(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="login-page">
      <div className="login-panel">
        <Brand />
        <div className="login-head">
          <h1>Acceso a caja</h1>
          <p>Ingresa con tu usuario de cajero.</p>
        </div>
        <form onSubmit={entrar}>
          <label>
            Usuario
            <input name="usuario" autoComplete="username" required autoFocus />
          </label>
          <label>
            Contraseña
            <input
              name="clave"
              type="password"
              autoComplete="current-password"
              required
            />
          </label>
          {error && (
            <p role="alert" className="alert">
              {error}
            </p>
          )}
          <button className="primary wide" disabled={busy}>
            Ingresar a caja <ArrowRight size={18} />
          </button>
        </form>
      </div>
    </main>
  );
}

function Terminal({ sesion, salir }: { sesion: Session; salir: () => void }) {
  const [tab, setTab] = useState<"Caja" | "Historial" | "Turnos">("Caja");
  const [articulos, setArticulos] = useState<Article[]>([]),
    [turnos, setTurnos] = useState<Shifts | null>(null);
  const [ticket, setTicket] = useState<Sale | null>(null),
    [error, setError] = useState("");
  const [version, setVersion] = useState(0);
  const actualizar = useCallback(async () => {
    try {
      const [arts, shifts] = await Promise.all([
        api<Article[]>("articulos/"),
        api<Shifts>("turnos/"),
      ]);
      setArticulos(arts);
      setTurnos(shifts);
      setVersion((v) => v + 1);
      setError("");
    } catch (e) {
      setError(mensaje(e));
    }
  }, []);
  useEffect(() => {
    void actualizar();
  }, [actualizar]);
  const turno = turnos?.actual;
  const tabs = [
    { name: "Caja", icon: Monitor },
    { name: "Historial", icon: History },
    { name: "Turnos", icon: Banknote },
  ] as const;
  return (
    <div className="shell">
      <aside className="side">
        <Brand />
        <nav aria-label="Principal">
          {tabs.map(({ name, icon: Icon }) => (
            <button
              key={name}
              className={name === tab ? "nav active" : "nav"}
              onClick={() => setTab(name)}
            >
              <Icon size={19} />
              {name}
            </button>
          ))}
        </nav>
        <div className="operator">
          <CircleUserRound size={22} />
          <div>
            <b>{sesion.usuario}</b>
            <small>Cajero</small>
          </div>
          <button
            aria-label="Cerrar sesión"
            className="icon"
            onClick={async () => {
              try {
                await api("sesion/salir/", {});
                salir();
              } catch (e) {
                setError(mensaje(e));
              }
            }}
          >
            <LogOut size={17} />
          </button>
        </div>
      </aside>
      <div className="work">
        <header className="top">
          <span>
            {sesion.empresa} <i>/</i> <strong>{sesion.caja}</strong>
          </span>
          <span className={"status " + (turno ? "on" : "")}>
            <i />
            {turno ? "Turno abierto" : "Turno cerrado"}
          </span>
        </header>
        <main className="workspace">
          <h1>
            {tab === "Caja"
              ? "Punto de venta"
              : tab === "Historial"
                ? "Historial de ventas"
                : "Turnos de caja"}
          </h1>
          {error && (
            <div className="alert" role="alert">
              {error} <button onClick={actualizar}>Volver a cargar</button>
            </div>
          )}
          {!turnos ? (
            <p>Cargando caja…</p>
          ) : (
            <>
              {tab === "Caja" &&
                (turno?.operador === sesion.usuario ? (
                  <Register
                    key={turno.id}
                    sesion={sesion}
                    turno={turno}
                    articulos={articulos}
                    actualizar={actualizar}
                    emitir={setTicket}
                  />
                ) : (
                  <ShiftPage
                    sesion={sesion}
                    turnos={turnos}
                    actualizar={actualizar}
                    soloApertura
                  />
                ))}
              {tab === "Turnos" && (
                <ShiftPage
                  sesion={sesion}
                  turnos={turnos}
                  actualizar={actualizar}
                />
              )}
              {tab === "Historial" && (
                <HistoryPage version={version} ver={setTicket} />
              )}
            </>
          )}
        </main>
      </div>
      {ticket && (
        <Receipt
          venta={ticket}
          sesion={sesion}
          turno={turno || null}
          cerrar={() => setTicket(null)}
          cambiar={(v) => {
            setTicket(v);
            void actualizar();
          }}
        />
      )}
    </div>
  );
}

export default function App() {
  const [sesion, setSesion] = useState<Session | null>(null),
    [lista, setLista] = useState(false),
    [error, setError] = useState("");
  useEffect(() => {
    api<Session>("sesion/")
      .then((s) => setSesion(s.usuario ? s : null))
      .catch((e) => setError(mensaje(e)))
      .finally(() => setLista(true));
  }, []);
  if (error)
    return (
      <main className="login-page">
        <div className="panel">
          <p role="alert">{error}</p>
          <button onClick={() => location.reload()}>Volver a conectar</button>
        </div>
      </main>
    );
  if (!lista) return <main className="login-page">Abriendo terminal…</main>;
  return sesion ? (
    <Terminal sesion={sesion} salir={() => setSesion(null)} />
  ) : (
    <Login onLogin={setSesion} />
  );
}
