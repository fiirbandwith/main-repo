import React, { useEffect, useState } from "react";
import {
  SafeAreaView,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from "react-native";
import { StatusBar } from "expo-status-bar";
import { FestivalMapCard, MobileZone } from "./components/FestivalMapCard";
import {
  fetchMobileSnapshot,
  MOBILE_WS_URL,
  patchZoneDensityMobile,
} from "./services/apiClient";
import { COLORS } from "./theme/tokens";

type MobileTab = "heatmap" | "alert" | "program";

export default function App() {
  const [tab, setTab] = useState<MobileTab>("heatmap");
  const [wsOnline, setWsOnline] = useState(false);
  const [zones, setZones] = useState<MobileZone[]>([]);
  const [schedule, setSchedule] = useState<any[]>([]);
  const [aiAlert, setAiAlert] = useState<any>(null);

  useEffect(() => {
    fetchMobileSnapshot()
      .then((snap) => {
        setZones(snap.heatmap || []);
        setSchedule(snap.cms?.schedule || []);
        setAiAlert(snap.aiAlert || null);
      })
      .catch(() => {});

    const ws = new WebSocket(MOBILE_WS_URL);
    ws.onopen = () => setWsOnline(true);
    ws.onclose = () => setWsOnline(false);
    ws.onmessage = (e) => {
      try {
        const msg = JSON.parse(e.data);
        if (msg.type === "INITIAL_STATE") {
          setZones(msg.data.heatmap || []);
          setSchedule(msg.data.cms?.schedule || []);
          setAiAlert(msg.data.aiAlert || null);
        } else if (msg.type === "HEATMAP_UPDATED") {
          setZones(msg.data);
        } else if (msg.type === "CMS_UPDATED") {
          setSchedule(msg.data.schedule || []);
        } else if (msg.type === "AI_ALERT_UPDATED") {
          setAiAlert(msg.data);
        }
      } catch {}
    };

    return () => ws.close();
  }, []);

  const handleDensityChange = async (zoneId: string, nextDensity: number) => {
    setZones((prev) =>
      prev.map((z) => (z.id === zoneId ? { ...z, density: nextDensity } : z))
    );
    try {
      const updated = await patchZoneDensityMobile(zoneId, nextDensity);
      setZones(updated);
    } catch {}
  };

  return (
    <SafeAreaView style={styles.root}>
      <StatusBar style="light" />
      <View style={styles.topBar}>
        <View>
          <Text style={styles.badge}>
            ORGANIZATORI TEREN • {wsOnline ? "WS LIVE" : "OFFLINE"}
          </Text>
          <Text style={styles.title}>BEACH, PLEASE!</Text>
        </View>
      </View>

      <View style={styles.tabRow}>
        {(
          [
            { id: "heatmap", label: "HARTĂ & ZONE" },
            { id: "alert", label: "ALERTĂ AI" },
            { id: "program", label: "PROGRAM" },
          ] as const
        ).map((item) => (
          <TouchableOpacity
            key={item.id}
            style={[styles.tabBtn, tab === item.id && styles.tabBtnActive]}
            onPress={() => setTab(item.id)}
          >
            <Text style={[styles.tabText, tab === item.id && styles.tabTextActive]}>
              {item.label}
            </Text>
          </TouchableOpacity>
        ))}
      </View>

      <ScrollView style={styles.body}>
        {tab === "heatmap" && (
          <FestivalMapCard zones={zones} onBoostDensity={handleDensityChange} />
        )}

        {tab === "alert" && (
          <View style={styles.card}>
            <Text style={styles.sectionTitle}>
              ANALIZĂ AI SECURITATE • RISC: {aiAlert?.riskLevel || "N/A"}
            </Text>
            <Text style={styles.label}>STARE ZONĂ:</Text>
            <Text style={styles.value}>
              {aiAlert?.zoneStatus || "Se așteaptă telemetria din teren..."}
            </Text>
            <Text style={[styles.label, { marginTop: 12 }]}>RECOMANDĂRI STEWARZI:</Text>
            <Text style={styles.value}>
              {aiAlert?.securityAdvice || "Nicio alertă activă."}
            </Text>
          </View>
        )}

        {tab === "program" &&
          schedule.map((item, idx) => (
            <View key={idx} style={styles.card}>
              <Text style={styles.sectionTitle}>
                {item.time} — {item.title}
              </Text>
              <Text style={styles.label}>{item.place}</Text>
              <Text style={styles.value}>{item.desc}</Text>
            </View>
          ))}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: COLORS.bg,
  },
  topBar: {
    backgroundColor: COLORS.surface,
    borderBottomWidth: 3,
    borderBottomColor: COLORS.line,
    padding: 14,
  },
  badge: {
    backgroundColor: COLORS.accent,
    color: COLORS.bg,
    fontWeight: "700",
    fontSize: 11,
    alignSelf: "flex-start",
    paddingHorizontal: 6,
    paddingVertical: 2,
    marginBottom: 4,
  },
  title: {
    color: COLORS.fg,
    fontSize: 20,
    fontWeight: "700",
  },
  tabRow: {
    flexDirection: "row",
    padding: 10,
    gap: 8,
    backgroundColor: COLORS.surface,
    borderBottomWidth: 2,
    borderBottomColor: COLORS.lineSoft,
  },
  tabBtn: {
    flex: 1,
    borderWidth: 2,
    borderColor: COLORS.line,
    backgroundColor: COLORS.surface2,
    paddingVertical: 10,
    alignItems: "center",
  },
  tabBtnActive: {
    backgroundColor: COLORS.accent,
    borderColor: COLORS.accent,
  },
  tabText: {
    color: COLORS.fg,
    fontWeight: "700",
    fontSize: 12,
  },
  tabTextActive: {
    color: COLORS.bg,
  },
  body: {
    flex: 1,
    padding: 12,
  },
  card: {
    borderWidth: 2,
    borderColor: COLORS.line,
    backgroundColor: COLORS.surface,
    padding: 12,
    marginBottom: 12,
  },
  sectionTitle: {
    color: COLORS.fg,
    fontWeight: "700",
    fontSize: 15,
    marginBottom: 8,
  },
  label: {
    color: COLORS.fgMuted,
    fontWeight: "700",
    fontSize: 12,
    marginBottom: 4,
  },
  value: {
    color: COLORS.fg,
    fontSize: 14,
    lineHeight: 20,
  },
});
