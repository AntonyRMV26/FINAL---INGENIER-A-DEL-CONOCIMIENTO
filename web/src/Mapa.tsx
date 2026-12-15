import { useEffect, useRef, useState } from "react";
import L from "leaflet";
import { LocateFixed, Maximize2, Minimize2 } from "lucide-react";
import "leaflet/dist/leaflet.css";
import { Ficha, Punto, folio, nombre } from "./datos";
const centro: Punto = [-12.065, -75.208];
type Props = {
  lista?: Ficha[];
  abrir?: (f: Ficha) => void;
  punto?: Punto;
  marcar?: (v: Punto) => void;
  hover?: string;
};
export default function Mapa({ lista, abrir, marcar, punto, hover }: Props) {
  const div = useRef<HTMLDivElement>(null),
    mapa = useRef<L.Map | null>(null);
  const [grande, ampliar] = useState(false),
    [sinRed, fallo] = useState(false);
  const capa = useRef<L.LayerGroup | null>(null),
    pines = useRef<Record<string, L.Marker>>({});
  const callback = useRef(abrir);
  callback.current = abrir;
  const reajustar = useRef(centrar);
  reajustar.current = centrar;
  function centrar() {
    const puntos: Punto[] = (lista || []).flatMap((f) =>
      f.meta.lat == null ? [] : [[f.meta.lat, f.meta.lon!]],
    );
    if (puntos.length)
      mapa.current?.fitBounds(puntos, {
        padding: [52, 65],
        maxZoom: 15,
        animate: false,
      });
    else mapa.current?.setView(centro, 13);
  }
  useEffect(() => {
    const m = L.map(div.current!, {
      zoomControl: false,
      zoomSnap: 0.25,
      scrollWheelZoom: false,
      attributionControl: false,
    }).setView(centro, 13);
    mapa.current = m;
    L.control.attribution({ position: "bottomright", prefix: false }).addTo(m);
    let cargadas = 0,
      errores = 0;
    const tiles = L.tileLayer(
      "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
      {
        attribution:
          '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
        maxZoom: 19,
      },
    );
    tiles.on("tileload", () => {
      cargadas++;
      fallo(false);
    });
    tiles.on("tileerror", () => {
      if (!cargadas && ++errores > 3) fallo(true);
    });
    tiles.addTo(m);
    L.control.zoom({ position: "topright" }).addTo(m);
    capa.current = L.layerGroup().addTo(m);
    if (marcar)
      m.on("click", (e) =>
        marcar([+e.latlng.lat.toFixed(6), +e.latlng.lng.toFixed(6)]),
      );
    const ro = new ResizeObserver(([entry]) => {
      if (!entry.contentRect.width) return;
      m.invalidateSize({ animate: false });
      if (!marcar) reajustar.current();
    });
    ro.observe(div.current!);
    function escape(e: KeyboardEvent) {
      if (e.key === "Escape") ampliar(false);
    }
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("keydown", escape);
      ro.disconnect();
      m.remove();
    };
  }, []);
  const firmas = lista?.map((f) => f.id + f.revision).join();
  const posiciones = lista
    ?.map((f) => f.id)
    .sort()
    .join();
  useEffect(() => {
    if (lista) centrar();
  }, [posiciones]);
  useEffect(() => {
    const c = capa.current!;
    c.clearLayers();
    pines.current = {};
    function pin(pos: Punto, tipo: string, titulo: string, texto: string) {
      const etiqueta = document.createElement("span");
      etiqueta.innerText = titulo;
      return L.marker(pos, {
        title: titulo,
        alt: titulo,
        icon: L.divIcon({
          className: "marca " + tipo,
          html: "<span>" + texto + "</span>",
          iconSize: [34, 34],
          iconAnchor: [17, 17],
        }),
      })
        .bindTooltip(etiqueta, { direction: "top", offset: [0, -18] })
        .addTo(c);
    }
    lista?.forEach((f) => {
      if (f.meta.lat == null) return;
      const marker = pin(
        [f.meta.lat, f.meta.lon!],
        f.prioridad.visible,
        folio(f) + " · " + nombre(f),
        String(f.numero),
      );
      marker.on("click", () => callback.current?.(f));
      pines.current[f.id] = marker;
    });
    if (punto) pin(punto, "punto", "Ubicación del reporte", "+");
  }, [firmas, punto]);
  useEffect(() => {
    Object.entries(pines.current).forEach(([id, m]) => {
      m.getElement()?.classList.toggle("resalta", id === hover);
      if (id === hover) m.openTooltip();
      else m.closeTooltip();
    });
  }, [hover, firmas]);
  return (
    <div
      className={"mapa " + (grande ? "grande" : "") + (marcar ? " editar" : "")}
    >
      <div
        ref={div}
        className="lienzo"
        role="region"
        aria-label="Mapa de Huancayo"
      />
      <div className="controles">
        <button title="Centrar mapa" onClick={centrar} type="button">
          <LocateFixed />
        </button>
        <button
          type="button"
          title={grande ? "Reducir mapa" : "Ampliar mapa"}
          onClick={() => ampliar(!grande)}
        >
          {grande ? <Minimize2 /> : <Maximize2 />}
        </button>
      </div>
      {sinRed && <span className="sinred">Cartografía sin conexión</span>}
      {lista && (
        <div className="leyenda">
          <span>
            <i className="P1" />
            Inmediata
          </span>
          <span>
            <i className="PV" />
            Por verificar
          </span>
          <span>
            <i className="normal" />
            Otras
          </span>
        </div>
      )}
    </div>
  );
}
