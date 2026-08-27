/**
 * A small picture of the product for the hero.
 *
 * Not a screenshot: a screenshot of a desktop app at this size is unreadable,
 * and a stock illustration says nothing. This is the app's actual behaviour —
 * a task, the steps narrated in plain English as they happen, and an approval
 * asked before anything is sent — drawn at a size where it can be read.
 */
export function AppPreview() {
  return (
    <div className="preview" aria-hidden="true">
      <div className="previewBar">
        <span className="previewDots">
          <i />
          <i />
          <i />
        </span>
        <span className="previewTitle">Assistant</span>
        <span className="previewBadge">Running locally</span>
      </div>

      <div className="previewBody">
        <div className="previewAsk">Reply to Dana about Thursday and put it in the calendar.</div>

        <ul className="previewSteps">
          <li className="is-done">Looked through your inbox</li>
          <li className="is-done">Read the message from Dana</li>
          <li className="is-done">Checked your calendar</li>
          <li className="is-active">Booked 2:00–3:00 pm Thursday</li>
        </ul>

        <div className="previewApprove">
          <div>
            <strong>Send this reply?</strong>
            <span>To dana@example.com — “Thursday at 2 works, booked it.”</span>
          </div>
          <span className="previewBtn">Send</span>
        </div>
      </div>
    </div>
  );
}
