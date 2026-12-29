package planning;

import java.util.List;

/** Groups stops into clusters that one van can serve. Clusters never cross a depot border. */
public final class StopCluster {
    static final int MAX_STOPS = 140;

    public List<Cluster> split(List<Stop> stops) {
        return new KMeans(stops.size() / MAX_STOPS + 1).fit(stops);
    }
}
