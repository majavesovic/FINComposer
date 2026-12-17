import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import Pagination from "./Pagination.jsx";
import Message from "./Message.jsx";
import TrackTable from "./TrackTable.jsx";
import AddToPlaylist from "./AddToPlaylist.jsx";
import { PlayerProvider } from "../context/PlayerContext.jsx";
import { mockFetch, sampleTracks } from "../test/utils.jsx";

describe("Pagination", () => {
  it("menja strane i zabranjuje izlazak iz opsega", async () => {
    const onChange = vi.fn();
    render(<Pagination page={1} pages={3} total={50} onChange={onChange} />);
    expect(screen.getByTestId("page-info")).toHaveTextContent("Strana 1 od 3 (50 rezultata)");
    expect(screen.getByText("← Prethodna")).toBeDisabled();
    await userEvent.click(screen.getByText("Sledeća →"));
    expect(onChange).toHaveBeenCalledWith(2);
  });
  it("ne prikazuje se bez rezultata", () => {
    const { container } = render(<Pagination page={1} pages={1} total={0} onChange={() => {}} />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("Message", () => {
  it("prikazuje varijante", () => {
    const { rerender, container } = render(<Message error="E" />);
    expect(screen.getByRole("alert")).toHaveTextContent("E");
    rerender(<Message success="S" />);
    expect(screen.getByRole("status")).toHaveTextContent("S");
    rerender(<Message>Info</Message>);
    expect(screen.getByText("Info")).toBeInTheDocument();
    rerender(<Message />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("TrackTable", () => {
  it("prikazuje metapodatke, razloge i dodatne akcije", () => {
    render(
      <PlayerProvider>
        <TrackTable tracks={[...sampleTracks, { id: 9, title: "Nema", artist: "X", available: false }]}
          reasons={["Zato što volite Pop"]} renderActions={(t) => <button>akcija {t.id}</button>} />
      </PlayerProvider>
    );
    expect(screen.getAllByTestId("track-row")).toHaveLength(4);
    expect(screen.getByText("Zato što volite Pop")).toBeInTheDocument();
    expect(screen.getByText("2:05")).toBeInTheDocument();
    expect(screen.getByText("akcija 2")).toBeInTheDocument();
    expect(screen.getByText("Nedostupno")).toBeInTheDocument();
    expect(screen.getByLabelText("Pusti Nema")).toBeDisabled();
  });
  it("ne renderuje praznu tabelu", () => {
    const { container } = render(<PlayerProvider><TrackTable tracks={[]} /></PlayerProvider>);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("AddToPlaylist", () => {
  const pls = [{ id: 7, name: "Leto" }];
  it("dodaje zapis i javlja uspeh", async () => {
    const f = mockFetch(() => ({ status: 201, body: {} }));
    const onDone = vi.fn();
    render(<AddToPlaylist trackId={3} playlists={pls} onDone={onDone} />);
    await userEvent.selectOptions(screen.getByLabelText("Dodaj zapis 3 u plejlistu"), "7");
    await waitFor(() => expect(onDone).toHaveBeenCalledWith({ ok: true, message: 'Dodato u plejlistu "Leto"' }));
    expect(f.mock.calls[0][0]).toBe("/api/playlists/7/tracks");
  });
  it("javlja gresku (duplikat)", async () => {
    mockFetch(() => ({ status: 409, body: { detail: "Zapis je već u plejlisti" } }));
    const onDone = vi.fn();
    render(<AddToPlaylist trackId={3} playlists={pls} onDone={onDone} />);
    await userEvent.selectOptions(screen.getByLabelText("Dodaj zapis 3 u plejlistu"), "7");
    await waitFor(() => expect(onDone).toHaveBeenCalledWith({ ok: false, message: "Zapis je već u plejlisti" }));
  });
  it("ne prikazuje se bez plejlisti", () => {
    const { container } = render(<AddToPlaylist trackId={1} playlists={[]} />);
    expect(container).toBeEmptyDOMElement();
  });
});
