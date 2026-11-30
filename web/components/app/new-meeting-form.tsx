"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { Alert, Button, Card, Field, Icon, SelectField } from "@/components/ui";
import { api } from "@/lib/api/browser";
import { errorMessage } from "@/lib/api/client";
import { GateText } from "@/components/billing/gate-text";
import type { Template } from "@/lib/api/types";

// "New meeting": POST /api/meetings, then on to the meeting's page. What the owner typed stays in
// the form after an error (the server never echoes the link back, and a Zoom link carries a
// password, so it is never put in a URL either). `busy` is true while a bot is already on a
// meeting: the server would answer 409, so the form says so instead. The title is optional
// (lead-designed: the designer's file has no such field): a pasted link has no calendar event to
// take a name from, so without one the list shows "Google Meet <code>". It is sent only when filled.
export function NewMeetingForm({ templates, busy }: { templates: Template[]; busy: boolean }) {
  const router = useRouter();
  const [url, setUrl] = useState("");
  const [title, setTitle] = useState("");
  const [templateId, setTemplateId] = useState(String(templates[0]?.id ?? ""));
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    setPending(true);
    setError(null);
    try {
      const name = title.trim();
      const meeting = await api.meetings.create({
        url: url.trim(),
        // No template in the list (not expected: every workspace has the standard four): send none and the
        // server uses the workspace's default, instead of `Number("")` = 0 and a `template_required` refusal.
        ...(templateId ? { template_id: Number(templateId) } : {}),
        ...(name ? { title: name } : {}),
      });
      router.push(`/meetings/${meeting.id}`);
    } catch (caught) {
      setError(errorMessage(caught));
      setPending(false);
      router.refresh();
    }
  }

  return (
    <Card title="New meeting">
      <form className="stack-sm" onSubmit={submit}>
        {error ? (
          <Alert kind="error">
            <GateText message={error} />
          </Alert>
        ) : null}
        {busy && !error ? (
          <Alert kind="info">A bot is already on a meeting. Wait for it to finish first.</Alert>
        ) : null}
        <div className="row-wrap">
          <div className="field-grow">
            <Field
              id="url"
              label="Meeting link"
              icon="link"
              type="url"
              required
              inputMode="url"
              autoComplete="off"
              placeholder="Paste a Google Meet, Microsoft Teams or Zoom link"
              value={url}
              onChange={(event) => setUrl(event.target.value)}
            />
          </div>
          <div className="field-fixed">
            <SelectField
              id="template_id"
              label="Notes template"
              options={templates.map((t) => [t.id, t.name] as const)}
              value={templateId}
              onChange={(event) => setTemplateId(event.target.value)}
            />
          </div>
          <Button disabled={pending || busy}>{pending ? "Sending..." : "Send note taker"}</Button>
        </div>
        <Field
          id="title"
          label="Title (optional)"
          autoComplete="off"
          maxLength={200}
          placeholder="What is this meeting about? For example, Weekly planning"
          value={title}
          onChange={(event) => setTitle(event.target.value)}
        />
        <p className="note send-note">
          <Icon name="info" size={15} />
          Tell participants that this meeting will be recorded.
        </p>
      </form>
    </Card>
  );
}
