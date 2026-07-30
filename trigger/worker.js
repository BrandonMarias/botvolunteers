/**
 * Cron trigger for the availability scrape.
 *
 * GitHub's own `schedule` event never fired for this repository — zero runs
 * across five consecutive slots on an uncongested minute, with Actions
 * operational. Cloudflare runs the clock instead and pokes the workflow
 * through the REST API. Everything else stays on GitHub: the scrape still
 * runs on Actions, the site is still served by Pages.
 */

const REPO = "BrandonMarias/botvolunteers";
const WORKFLOW = "publish.yml";
const REF = "master";

async function dispatch(env) {
  const res = await fetch(
    `https://api.github.com/repos/${REPO}/actions/workflows/${WORKFLOW}/dispatches`,
    {
      method: "POST",
      headers: {
        Authorization: `Bearer ${env.GITHUB_TOKEN}`,
        Accept: "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "Content-Type": "application/json",
        // GitHub rejects API calls without a User-Agent.
        "User-Agent": "botvolunteers-trigger",
      },
      body: JSON.stringify({ ref: REF }),
    }
  );

  // A successful dispatch returns 204 with no body.
  if (res.status === 204) return { ok: true, status: 204 };

  return { ok: false, status: res.status, body: await res.text() };
}

export default {
  async scheduled(event, env, ctx) {
    const r = await dispatch(env);
    if (r.ok) {
      console.log("dispatched", WORKFLOW);
    } else {
      // Surfaced in `wrangler tail` and the Workers dashboard logs. The most
      // likely cause is an expired token: fine-grained PATs last a year.
      console.error(`dispatch failed ${r.status}: ${r.body}`);
    }
  },

  /**
   * Manual check, so you can confirm the token works without waiting for the
   * next cron. Requires the same secret as a query param, otherwise anyone
   * who found the URL could spin up scrapes at will.
   */
  async fetch(request, env) {
    const key = new URL(request.url).searchParams.get("key");
    if (!env.TRIGGER_KEY || key !== env.TRIGGER_KEY) {
      return new Response("not found", { status: 404 });
    }
    const r = await dispatch(env);
    return new Response(
      r.ok ? "dispatched\n" : `failed ${r.status}: ${r.body}\n`,
      { status: r.ok ? 200 : 502 }
    );
  },
};
