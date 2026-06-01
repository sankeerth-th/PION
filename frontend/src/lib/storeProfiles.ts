export type StoreKey = "memphis" | "collierville";

export type StoreProfile = {
  key: StoreKey;
  display_name: string;
  address: string;
  footer: string;
};

export const STORE_PROFILES: Record<StoreKey, StoreProfile> = {
  memphis: {
    key: "memphis",
    display_name: "Novelty King Memphis",
    address: "3090 Broad Ave, Memphis, TN 38112",
    footer: "📍 Available at Novelty King Memphis"
  },
  collierville: {
    key: "collierville",
    display_name: "Novelty King Collierville",
    address: "325 S Byhalia Rd, Collierville, TN 38017",
    footer: "📍 Available at Novelty King Collierville"
  }
};
