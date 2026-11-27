import React from "react";

export default function Profile({ profile }) {
  const max = Math.max(1, ...profile.hourly_activity);
  return (
    <section>
      <h2>Daily routine (events per hour, UTC)</h2>
      <div className="hours">
        {profile.hourly_activity.map((v, h) => (
          <div key={h} title={`${h}:00 - ${v}`}>
            <div style={{ height: `${(v / max) * 100}%` }} />
            <span>{h}</span>
          </div>
        ))}
      </div>
      <p>Night-time activity ratio: <b>{profile.night_activity_ratio}</b> · Deleted events: <b>{profile.deleted_event_count}</b></p>
      <div className="two">
        <div><h3>Top contacts</h3><ul>{profile.top_contacts.map(([c, n]) => <li key={c}>{c} <b>{n}</b></li>)}</ul></div>
        <div><h3>Top domains</h3><ul>{profile.top_domains.map(([c, n]) => <li key={c}>{c} <b>{n}</b></li>)}</ul></div>
      </div>
    </section>
  );
}
