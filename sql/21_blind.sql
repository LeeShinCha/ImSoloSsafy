CREATE TABLE blind_room (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT now(),
    started_at timestamptz
);
CREATE TABLE blind_seat (
    user_id uuid PRIMARY KEY REFERENCES app_user(id) ON DELETE CASCADE,
    room_id uuid NOT NULL REFERENCES blind_room(id) ON DELETE CASCADE,
    seat smallint NOT NULL CHECK (seat BETWEEN 1 AND 10),
    UNIQUE (room_id, seat)
);
CREATE TABLE blind_message (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    room_id uuid NOT NULL REFERENCES blind_room(id) ON DELETE CASCADE,
    sender_id uuid NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    seat smallint NOT NULL,
    body varchar(300) NOT NULL
);
CREATE INDEX blind_message_room_idx ON blind_message(room_id, id DESC);
