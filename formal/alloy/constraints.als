module constraints

sig User {}

sig Session {
  sessionUser: one User
}

sig AcceptedSession in Session {}
sig RevokedSession in Session {}
sig ExpiredSession in Session {}

sig Device {
  owner: one User
}

sig ActiveDevice in Device {}

sig SignedPreKey {
  spkDevice: one Device
}

sig CurrentSPK in SignedPreKey {}

sig PublicKey {}

sig OneTimePrekey {
  opkDevice: one Device,
  pub: one PublicKey
}

sig AvailableOPK in OneTimePrekey {}
sig ClaimedOPK in OneTimePrekey {}

pred AcceptedSessionsAreLive {
  no AcceptedSession & (RevokedSession + ExpiredSession)
}

pred ClaimedOPKsAreNotAvailable {
  no ClaimedOPK & AvailableOPK
}

pred SingleActiveDevicePerUser {
  all u: User | lone (u.~owner & ActiveDevice)
}

pred SingleCurrentSPKPerDevice {
  all d: Device | lone (d.~spkDevice & CurrentSPK)
}

pred UniqueOPKPubPerDevice {
  all d: Device |
    all disj o1, o2: OneTimePrekey |
      o1.opkDevice = d and o2.opkDevice = d implies o1.pub != o2.pub
}

pred BundleServable[u: User] {
  some d: Device |
    d.owner = u and
    d in ActiveDevice and
    some s: SignedPreKey |
      s.spkDevice = d and
      s in CurrentSPK
}

pred IntendedTrackAState {
  AcceptedSessionsAreLive
  ClaimedOPKsAreNotAvailable
  SingleActiveDevicePerUser
  SingleCurrentSPKPerDevice
  UniqueOPKPubPerDevice
}

pred ExampleState {
  IntendedTrackAState
  some User
  some Device
  some SignedPreKey
}

pred BundleServableExample {
  IntendedTrackAState
  some u: User | BundleServable[u]
}

pred ViolatesAcceptedSessionLiveness {
  ClaimedOPKsAreNotAvailable
  SingleActiveDevicePerUser
  SingleCurrentSPKPerDevice
  UniqueOPKPubPerDevice
  some s: Session | s in AcceptedSession and s in (RevokedSession + ExpiredSession)
}

pred ViolatesSingleActiveDevice {
  AcceptedSessionsAreLive
  ClaimedOPKsAreNotAvailable
  SingleCurrentSPKPerDevice
  UniqueOPKPubPerDevice
  some u: User | #(u.~owner & ActiveDevice) > 1
}

pred ViolatesSingleCurrentSPK {
  AcceptedSessionsAreLive
  ClaimedOPKsAreNotAvailable
  SingleActiveDevicePerUser
  UniqueOPKPubPerDevice
  some d: Device | #(d.~spkDevice & CurrentSPK) > 1
}

pred ViolatesUniqueOPKPubPerDevice {
  AcceptedSessionsAreLive
  ClaimedOPKsAreNotAvailable
  SingleActiveDevicePerUser
  SingleCurrentSPKPerDevice
  some d: Device |
    some disj o1, o2: OneTimePrekey |
      o1.opkDevice = d and o2.opkDevice = d and o1.pub = o2.pub
}

pred ViolatesClaimedOPKAvailability {
  AcceptedSessionsAreLive
  SingleActiveDevicePerUser
  SingleCurrentSPKPerDevice
  UniqueOPKPubPerDevice
  some o: OneTimePrekey | o in ClaimedOPK and o in AvailableOPK
}

run ExampleState for 4
run BundleServableExample for 4
run ViolatesAcceptedSessionLiveness for 4
run ViolatesSingleActiveDevice for 4
run ViolatesSingleCurrentSPK for 4
run ViolatesUniqueOPKPubPerDevice for 4
run ViolatesClaimedOPKAvailability for 4
