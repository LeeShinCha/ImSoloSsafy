ALTER TABLE blind_seat ADD COLUMN choice smallint CHECK (choice BETWEEN 1 AND 10 AND choice <> seat);
ALTER TABLE friend_pair DROP CONSTRAINT friend_pair_source_check;
ALTER TABLE friend_pair ADD CONSTRAINT friend_pair_source_check CHECK (source IN ('REQUEST','INTRO','BLIND'));
