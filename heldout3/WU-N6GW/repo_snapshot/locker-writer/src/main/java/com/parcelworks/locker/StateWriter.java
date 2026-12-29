package com.parcelworks.locker;

import java.util.ArrayList;
import java.util.Iterator;
import java.util.List;

public class StateWriter {
    private static final int BATCH = 500;
    private final StateTable table;

    public StateWriter(StateTable table) { this.table = table; }

    public int write(Iterator<LockerEvent> events) {
        int rows = 0;
        List<LockerEvent> buffer = new ArrayList<>(BATCH);
        while (events.hasNext()) {
            buffer.add(events.next());
            if (buffer.size() < BATCH) {
                continue;
            }
            rows += table.upsert(buffer);
            buffer = new ArrayList<>(BATCH);
        }
        return rows;
    }
}
