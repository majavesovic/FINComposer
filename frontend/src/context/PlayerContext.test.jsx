import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { PlayerProvider, usePlayer } from "./PlayerContext.jsx";
import PlayerBar from "../components/PlayerBar.jsx";
import { mockFetch, sampleTracks } from "../test/utils.jsx";

let player;
function Grab() {
  player = usePlayer();
  return null;
}

function setup() {
  const f = mockFetch(() => ({ status: 202, body: {} }));
  localStorage.setItem("fin_token", "tok");
  render(<PlayerProvider><Grab /><PlayerBar /></PlayerProvider>);
  return f;
}

const events = (f) => f.mock.calls.filter(([u]) => u === "/api/history/events").map(([, o]) => JSON.parse(o.body));

describe("PlayerContext + PlayerBar", () => {
  it("pusta red, prikazuje naslov i izvođača i salje started", async () => {
    const f = setup();
    expect(screen.getByText("Ništa se ne reprodukuje")).toBeInTheDocument();
    act(() => player.playQueue(sampleTracks, 0));
    expect(screen.getByTestId("player-title")).toHaveTextContent("Sunce");
    expect(screen.getByTestId("player-artist")).toHaveTextContent("Ana");
    expect(player.audio.src).toContain("/api/catalog/tracks/1/stream?token=tok");
    act(() => player.audio.dispatchEvent(new Event("play")));
    expect(screen.getByLabelText("Pauziraj")).toBeInTheDocument();
    await waitFor(() => expect(events(f)).toHaveLength(1));
    expect(events(f)[0]).toMatchObject({ track_id: 1, event_type: "started" });
    expect(screen.getByText("1 / 3")).toBeInTheDocument();
  });

  it("sledeći pre kraja salje skipped, kraj zapisa salje completed i prelazi dalje", async () => {
    const f = setup();
    act(() => player.playQueue(sampleTracks, 0));
    act(() => player.audio.dispatchEvent(new Event("play")));
    await userEvent.click(screen.getByLabelText("Sledeći"));
    expect(screen.getByTestId("player-title")).toHaveTextContent("Kisa");
    act(() => player.audio.dispatchEvent(new Event("play")));
    act(() => player.audio.dispatchEvent(new Event("ended")));
    expect(screen.getByTestId("player-title")).toHaveTextContent("Vetar");
    await waitFor(() => expect(events(f).map((e) => e.event_type)).toEqual(["started", "skipped", "started", "completed"]));
    await userEvent.click(screen.getByLabelText("Prethodni"));
    expect(screen.getByTestId("player-title")).toHaveTextContent("Kisa");
  });

  it("pauza/nastavak, premotavanje i jačina", async () => {
    setup();
    act(() => player.playQueue(sampleTracks, 1));
    act(() => player.audio.dispatchEvent(new Event("play")));
    Object.defineProperty(player.audio, "paused", { configurable: true, get: () => false });
    await userEvent.click(screen.getByTestId("play-toggle"));
    expect(HTMLMediaElement.prototype.pause).toHaveBeenCalled();
    act(() => player.audio.dispatchEvent(new Event("pause")));
    expect(screen.getByLabelText("Pusti")).toBeInTheDocument();
    Object.defineProperty(player.audio, "paused", { configurable: true, get: () => true });
    await userEvent.click(screen.getByTestId("play-toggle"));
    expect(HTMLMediaElement.prototype.play).toHaveBeenCalled();
    act(() => player.seek(42));
    expect(player.currentTime).toBe(42);
    act(() => player.setVolume(0.3));
    expect(player.audio.volume).toBeCloseTo(0.3);
    act(() => {
      player.audio.currentTime = 10;
      player.audio.dispatchEvent(new Event("timeupdate"));
    });
    act(() => player.prev()); // > 3 s -> vraca na početak istog zapisa
    expect(player.audio.currentTime).toBe(0);
    act(() => player.stop());
    expect(screen.getByText("Ništa se ne reprodukuje")).toBeInTheDocument();
  });

  it("prikazuje razumljivu poruku kada datoteka nije dostupna", () => {
    setup();
    act(() => player.playQueue(sampleTracks, 0));
    act(() => player.audio.dispatchEvent(new Event("error")));
    expect(screen.getByRole("alert")).toHaveTextContent('Audio datoteka za "Sunce" nije dostupna ili je neispravna.');
  });

  it("ne pokusava da pusti zapis oznacen kao nedostupan", () => {
    setup();
    act(() => player.playQueue([{ ...sampleTracks[0], available: false }], 0));
    expect(screen.getByRole("alert")).toHaveTextContent("trenutno nije dostupan");
  });

  it("prazan red i kraj reda", () => {
    setup();
    act(() => player.playQueue([], 0));
    expect(screen.getByRole("alert")).toHaveTextContent("Nema zapisa za reprodukciju.");
    act(() => player.playTrack(sampleTracks[2]));
    act(() => player.next());
    expect(player.isPlaying).toBe(false);
    act(() => player.prev());
    expect(player.audio.currentTime).toBe(0);
  });

  it("obradjuje blokiran autoplay", async () => {
    HTMLMediaElement.prototype.play.mockImplementationOnce(() => Promise.reject(Object.assign(new Error("x"), { name: "NotAllowedError" })));
    setup();
    act(() => player.playQueue(sampleTracks, 0));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Pritisnite"));
  });

  it("usePlayer van providera baca gresku", () => {
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    expect(() => render(<Grab />)).toThrow();
    spy.mockRestore();
  });
});
