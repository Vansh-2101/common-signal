import type { ReactNode } from "react";

export function SiteHeader({lab = false, children}: {lab?: boolean; children?: ReactNode}) {
  return <header className="topbar"><div className="shell brand-row">
    <a className="brand" href="/"><span className="mark" aria-hidden="true"><i/><i/><i/><i/></span>Common Signal</a>
    <nav aria-label="Main navigation">
      <a href="/" aria-current={lab ? undefined : "page"}>About</a>
      <a href="/lab" aria-current={lab ? "page" : undefined}>Lab</a>
    </nav>
    {children}
  </div></header>;
}

export function Intro() {
  return <>
    <SiteHeader />
    <main className="shell landing">
      <section className="landing-hero">
        <div className="landing-copy">
          <h1>Can two robots<br />learn to talk<span>?</span></h1>
          <p>One sees the goal. The other can move. Give them four letters and watch them figure out how to work together.</p>
          <a className="launch-link" href="/lab">Open the live lab <span aria-hidden="true">→</span></a>
        </div>
        <div className="landing-diagram" aria-label="Example. The scout wants East and sends B. The rover reads B and moves East.">
          <div className="diagram-scene">
            <div className="diagram-rover"><i/><i/></div>
            <div className="diagram-trail"><i/><i/><i/></div>
            <div className="diagram-goal"><i/></div>
          </div>
          <div className="diagram-message">
            <div><small>Scout wants</small><strong>→ East</strong></div>
            <b aria-hidden="true">B</b>
            <div><small>Rover moves</small><strong>→ East</strong></div>
          </div>
        </div>
      </section>
      <section className="landing-experiment" aria-labelledby="watch-title">
        <h2 id="watch-title">What you’ll see</h2>
        <div className="landing-steps">
          <article><h3>Learn a code</h3><p>The scout tries sending letters. The rover tries moving in response. Feedback helps both repeat what worked.</p></article>
          <article><h3>Scramble it</h3><p>Change the letters in transit. The rover receives a different letter, even when the scout sends the one it learned.</p></article>
          <article><h3>Try again</h3><p>Let them practice with the scramble still on. Then see if they can reach the goal on a maze they’ve never seen.</p></article>
        </div>
      </section>
      <section className="landing-question">
        <div><h2>What are we testing?</h2>
          <p>Can two agents with different information agree on a shared code? If the channel changes, can they adapt and use that new code somewhere unfamiliar?</p>
          <p>The lab checks the same ten directions at each stage. A green dot means the rover chose the direction the scout intended.</p></div>
        <a className="launch-link" href="/lab">Run the experiment <span aria-hidden="true">→</span></a>
      </section>
    </main>
  </>;
}
