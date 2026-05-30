//! ratatui dashboard. PROMPT §7.
//!
//! Two panes:
//!   left:  coverage gauge + edge count + crashes + budget
//!   right: scrolling thoughts + status log
//!
//! Real implementation subscribes to `ws://arcp-runtime:8080/arcp`, parses
//! `Event` frames, and writes `artifact_ref` payloads to `./crashes/`. The
//! published `arcp-client` crate exposes `ARCPClient`; we wire to it in
//! production. This stub renders synthetic events so `make up` shows a
//! working dashboard even before the runtime is fully online.

use anyhow::Result;
use arcp_stubs::Event;
use crossterm::event::{self, KeyCode, KeyEventKind};
use crossterm::execute;
use crossterm::terminal::{disable_raw_mode, enable_raw_mode, EnterAlternateScreen, LeaveAlternateScreen};
use ratatui::backend::CrosstermBackend;
use ratatui::layout::{Constraint, Direction, Layout};
use ratatui::style::{Color, Modifier, Style};
use ratatui::text::{Line, Span};
use ratatui::widgets::{Block, Borders, Gauge, List, ListItem, Paragraph};
use ratatui::Terminal;
use std::collections::VecDeque;
use std::time::Duration;
use tokio::sync::mpsc;

#[derive(Default)]
struct Ui {
    edges: u32,
    edges_total: u32,
    corpus: usize,
    crashes: usize,
    usd_remaining: f64,
    credits_remaining: f64,
    log: VecDeque<String>,
    status: String,
}

#[tokio::main]
async fn main() -> Result<()> {
    let (tx, mut rx) = mpsc::unbounded_channel::<Event>();

    // In production: connect ws://, parse Events, forward through tx.
    // Here we just spawn a demo loop so `make up` shows a populated UI.
    tokio::spawn(async move {
        let _ = synthetic_event_loop(tx).await;
    });

    enable_raw_mode()?;
    let mut stdout = std::io::stdout();
    execute!(stdout, EnterAlternateScreen)?;
    let backend = CrosstermBackend::new(stdout);
    let mut terminal = Terminal::new(backend)?;

    let mut state = Ui {
        edges_total: 1024,
        usd_remaining: 1.00,
        credits_remaining: 50000.0,
        status: "connecting".into(),
        ..Default::default()
    };

    let res = run_loop(&mut terminal, &mut state, &mut rx).await;

    disable_raw_mode()?;
    execute!(terminal.backend_mut(), LeaveAlternateScreen)?;
    terminal.show_cursor()?;
    res
}

async fn run_loop(
    terminal: &mut Terminal<CrosstermBackend<std::io::Stdout>>,
    state: &mut Ui,
    rx: &mut mpsc::UnboundedReceiver<Event>,
) -> Result<()> {
    let mut tick = tokio::time::interval(Duration::from_millis(150));
    loop {
        // Drain pending events.
        while let Ok(ev) = rx.try_recv() {
            apply_event(state, &ev);
        }
        terminal.draw(|f| render(f, state))?;
        tokio::select! {
            _ = tick.tick() => {}
            ev = poll_key() => {
                if let Some(code) = ev {
                    match code {
                        KeyCode::Char('q') | KeyCode::Esc => break,
                        _ => {}
                    }
                }
            }
        }
    }
    Ok(())
}

async fn poll_key() -> Option<KeyCode> {
    tokio::task::spawn_blocking(|| {
        if event::poll(Duration::from_millis(50)).ok()? {
            if let Ok(event::Event::Key(k)) = event::read() {
                if k.kind == KeyEventKind::Press {
                    return Some(k.code);
                }
            }
        }
        None
    }).await.ok().flatten()
}

fn apply_event(s: &mut Ui, ev: &Event) {
    match ev {
        Event::Status(st) => { s.status = st.phase.clone(); s.log.push_back(format!("[status] {}", st.phase)); }
        Event::Thought(t) => { s.log.push_back(format!("[thought] {}", t.text)); }
        Event::Log(l) => { s.log.push_back(format!("[log] {}", l.message)); }
        Event::Metric(m) => {
            match m.name.as_str() {
                "coverage.edges" => s.edges = m.value as u32,
                "crashes.unique" => s.crashes = m.value as usize,
                "cost.inference" => s.usd_remaining = (s.usd_remaining - m.value).max(0.0),
                "harness.exec" => s.credits_remaining = (s.credits_remaining - m.value).max(0.0),
                _ => {}
            }
        }
        Event::Progress(p) => {
            s.edges = p.current as u32;
            if let Some(t) = p.total { s.edges_total = t as u32; }
        }
        Event::ArtifactRef(_) => {
            // Real client writes ./crashes/<sha256>.bin and rings the bell.
            s.crashes += 1;
            s.log.push_back("[crash] new artifact_ref received".into());
        }
    }
    while s.log.len() > 200 { s.log.pop_front(); }
}

fn render(f: &mut ratatui::Frame, s: &Ui) {
    let cols = Layout::default()
        .direction(Direction::Horizontal)
        .constraints([Constraint::Percentage(45), Constraint::Percentage(55)])
        .split(f.area());

    // Left pane.
    let left = Layout::default()
        .direction(Direction::Vertical)
        .constraints([
            Constraint::Length(3),
            Constraint::Length(3),
            Constraint::Length(3),
            Constraint::Length(3),
            Constraint::Min(0),
        ])
        .split(cols[0]);

    let ratio = if s.edges_total == 0 { 0.0 } else { (s.edges as f64 / s.edges_total as f64).clamp(0.0, 1.0) };
    let gauge = Gauge::default()
        .block(Block::default().borders(Borders::ALL).title("Coverage"))
        .gauge_style(Style::default().fg(Color::Green))
        .ratio(ratio)
        .label(format!("{} / {}", s.edges, s.edges_total));
    f.render_widget(gauge, left[0]);

    f.render_widget(
        Paragraph::new(format!("corpus: {}", s.corpus))
            .block(Block::default().borders(Borders::ALL).title("Corpus")),
        left[1],
    );
    f.render_widget(
        Paragraph::new(format!("unique: {}", s.crashes))
            .block(Block::default().borders(Borders::ALL).title("Crashes")),
        left[2],
    );
    f.render_widget(
        Paragraph::new(format!("USD: {:.4}   credits: {:.0}", s.usd_remaining, s.credits_remaining))
            .block(Block::default().borders(Borders::ALL).title("Budget remaining")),
        left[3],
    );
    f.render_widget(
        Paragraph::new(Line::from(vec![
            Span::styled("status: ", Style::default().add_modifier(Modifier::BOLD)),
            Span::raw(&s.status),
        ]))
        .block(Block::default().borders(Borders::ALL).title("Status")),
        left[4],
    );

    // Right pane: log.
    let items: Vec<ListItem> = s.log.iter().rev().take(cols[1].height as usize)
        .map(|l| ListItem::new(l.as_str())).collect();
    let log_widget = List::new(items)
        .block(Block::default().borders(Borders::ALL).title("Events (q to quit)"));
    f.render_widget(log_widget, cols[1]);
}

/// Demo event generator so the dashboard isn't a blank screen against the
/// stubbed runtime.
async fn synthetic_event_loop(tx: mpsc::UnboundedSender<Event>) -> Result<()> {
    use arcp_stubs::{Log, Metric, Progress, Status, Thought};
    let _ = tx.send(Event::Status(Status::new("analyzing_binary")));
    tokio::time::sleep(Duration::from_millis(500)).await;
    let _ = tx.send(Event::Status(Status::new("seeding_corpus")));
    tokio::time::sleep(Duration::from_millis(500)).await;
    let _ = tx.send(Event::Status(Status::new("mutating")));
    let _ = tx.send(Event::Thought(Thought::new(
        "Symbol decode_array_len reads 4 bytes. Trying length=0xFFFFFFFF at depth 6.")));
    let mut edges = 0u32;
    loop {
        edges = (edges + 7).min(1024);
        let _ = tx.send(Event::Progress(Progress::new(edges as i64, Some(1024), Some("edges".into()))));
        let _ = tx.send(Event::Metric(Metric::counter("harness.exec", 20.0, "credits")));
        if edges >= 1024 { break; }
        tokio::time::sleep(Duration::from_millis(400)).await;
        let _ = tx.send(Event::Log(Log::info(format!("strategy round complete, edges={}", edges))));
    }
    Ok(())
}
