#import "@preview/charged-ieee:0.1.4": ieee
#import "@preview/cetz:0.3.4"
#let nick = [_Veracity_]
#show: ieee.with(
  title: [#nick: End-to-end Encrypted Messaging with _*Forward Secrecy*_ and _*Post-Compromise Security*_],
  abstract: [
We present the #nick, an end-to-end encrypted (E2EE) messaging system that far exceeds project requirements. 
X3DH and Double Ratchet are implemented to provide forward secrecy and post-compromise security. 
Client-side secrets such as prekeys and ratchet states are encrypted at rest via OS-keyring-backed encryption AES-256-GCM-SIV with per-purpose HKDF derivation.
For authentication we pair Argon2id-hashed password with TOTP two-factor authentication.
Collectively, they provide security grantees far beyond what password-only and static-key baselines can offer.

Beyond implementation, formal verification of 11 security properties across auth, session, and device-key lifecycles are performed using TLA+ and Alloy @kuppe2019tla @jackson_alloy_2012. We further adopted NIST statistical test suite to verify in-transit data randomness. Overall, our project amounts to ~20,000 lines of Python code.
  ],
  authors: (
    (
      name: "WANG Yuqi",
    ),
    (
      name: "YANG Xikun",
    ),
    (
      name: "YANG Jinkun",
    ),
    (
      name: "CUI Mingyue",
    ),
    (
      name: "GAO Ningcong",
    ),
  ),
  bibliography: bibliography("refs.bib"),
  figure-supplement: [Fig.],
)

= INTRODUCTION

#let paragraph(x) = [*#x* #h(.5em)]

== What We Built

This report presents #nick, a desktop E2EE messenger app. All _baseline features_ as required by this project have been _completely_ fulfilled, which we discuss below, along with any _advanced features_ that we implemented. We included a full requirements fulfillment checklist can be found in the @sec:checklist and a full analysis of the security advantages offered by the advanced features at @sec:analysis.

#v(.5em)
*Baseline Security Features.#h(.5em) * Ordinary messaging system relies on a trusted server. However, since #nick operates under an Honest-but-Curious (HbC) model, we implemented E2EE 1:1 messaging with server-side ciphertext store-and-forward. As per requirement by the project, we also implemented timed self-destruct messages, a friend request workflow (also opaque to server) with anti-spam measures, delivery status indicators (delivered / read), conversation list with unread counter badge, hashed password, and OTP authentication. All of the above are sent over TLS-secure transport @rfc8446_tls13_2018. 

#v(.5em)
*Advanced Security Features.#h(.5em) * Since the specification permits _any_ protocol that is appropriate under the HbC threat model, we push this to the extreme, and implemented the full _Signal Cryptographic Stack_ #footnote[#link("https://signal.org/docs/")]. 
Most notably, we implemented:
#v(.5em)
- *X3DH*: async Diffie-Hellman (DH) key agreement @x3dh_signal_2016
- *Double Ratchet* for forward secrecy and post-compromise recovery @double_ratchet_signal_2025.

#figure(
  placement: top,
  caption: [Illustration of user interaction logic with our #nick messenger. We offer intuitive and user-friendly UI/UX. ],
  image("figures/user_experience.png")
)

\ All client-side secrets (identity keys, ratchet states, X3DH prekeys, and session tokens) are encrypted at rest via AES-256-GCM-SIV with per-purpose HKDF key derivation @rfc8452_aes_gcm_siv_2019 @rfc5869_hkdf_2010, all of which backed by *OS Keyring*. 
Authentication utilizes Argon2id password hashing, paired with *Time-based One-Time Password (TOTP)* two-factor authentication for maximum account security @rfc9106_argon2_2021 @rfc6238_totp_2011. 

#v(.5em)
*User Interface. * We built a chat UI with an early MacOS Aqua style. Firstly, event notifications including sending failures, message destruct timer updates, message rejections, and device fingerprint change notifications are all visible in the main interface, instead of hiding them in logs. Secondly, timestamps for newly-arrived messages, system notifications, accept/reject labels, and friend request prompts are all shown directly in the message timeline. Moreover, our UI/UX is intuitive. For example, when a message is rejected, users are provided with next-step guidance (e.g., option to resend a friend request), instead of just an error banner. In terms of program structure, we use a GUI-Controller-Service architecture. The GUI does not directly interact with business logic. Instead, everything is managed by the Controller, which makes the user interface system easier to maintain.

#v(.5em)
#paragraph[Evaluation.] For evaluation we utilized TLA+/Alloy to formally verify client-server security @jackson_alloy_2012, and use MITM interception and NIST 800-22 randomness statistical test suite to verify the client-client message confidentiality.

#pagebreak()
== Key Security Properties

#nick provides arguably the highest-possible level of security attainable given the time limit of this project. Specifically, we provide the following security properties, most of which arise from the aforementioned _advanced features_: 
#v(.5em)
1. *Forward Secrecy. * Defends against _Past Key Compromise_: even if long-term private key was stolen, _*past messages are safe*_, which is not possible with traditional key transport. This is primarily attained through ephemeral key agreement (DH) and immediate deletion of shared secret after deriving message key; the KDF chain in Double Ratchet also contributes @x3dh_signal_2016 @double_ratchet_signal_2025. 
#v(.5em)
2. *Post-Compromise Security. * Defends against _Current Key Compromise_: even if security keys are compromised now, _*future messages are safe*_, which is not possible with traditional static shared key.This is attained through Double Ratchet's _slow ratchet_: each new DH ratchet step introduces completely resets shared secret. Thus, any attacker who obtained a past key is quickly locked out of future messages within a single turn of message @double_ratchet_signal_2025.
#v(.5em)
3. *Replay and Reorder Resistance.* Defends against _Network Attacker Replay/Reorder_: even if attacker replays old ciphertext, or reorders messages in transit, _*duplicates are rejected and ordering is preserved*_. Double Ratchet's per-message ratchet counter is inherently resistant to message replays. Reordering is also countered by maintaining a skipped-message window (up to 1000 skipped message per KDF chain). Furthermore, the use of One-time Prekey (OPK) also makes our system resistant to X3DH initialization replay @double_ratchet_signal_2025 @x3dh_signal_2016.
#v(.5em)
4. *Message Length Confidentiality.* Defends against _Ciphertext Length Leakage_: even if ciphertext were known, _*original message lengths cannot be reverse-engineered exactly*_. This is attained through 0x80-then-zero padding to 80-byte block boundaries, following Signal's production parameters @signal_ios_padding_2022.
#v(.5em)
5. *Nonce-Misuse Resistance.* Defends against _Implementation-Level Nonce Reuse_: even if a nonce is accidentally reused, _*confidentiality degrades gracefully*_, which would have been catastrophic with ordinary AES-GCM; this is attained through using AES-GCM-SIV; attacker learns only whether two plaintexts are identical, and is unable to recover plaintext directly. This is attained through AES-256-GCM-SIV, which provides the SIV (Synthetic IV) construction on top of standard AEAD @rfc8452_aes_gcm_siv_2019.
#v(.5em)
6. *Encryption-at-Rest.* Defends against _Physical Device Theft_: even if the local database got exfiltrated, _*local secrets remain encrypted*_ as decryption requires OS keyring. This is attained through per-purpose HKDF key derivation via OS-keyring-guarded root secret with context-bound associated data @rfc5869_hkdf_2010. This prevents malicious actors from transplanting ciphertext across terminal.


= THREAT MODEL
== Adversary Model<sec:adversary>
We adopted _much *stricter*_ threat models than what the three listed in the project specification. 

#v(.5em)
*Honest-but-Curious (HbC) Sever.* #h(.5em) The server executes the protocol faithfully, but attempts to learn as much as possible within these constraints. Specifically, it can observe username, user relations, logout events, active-device state, prekey upload/claiming, message packet metadata, ciphertext size, and traffic timing. It cannot, however, decrypt message payloads of gain access to user's locally encrypted client secrets. The server cannot even differentiate the type of data that is being sent (e.g., regular message or friend request). 

#v(.5em)
*Network Attacker.* #h(.5em) We account for an almighty network attacker controlling the entire communication channel, and can eavesdrop, delay, drop, replay, reorder, duplicate, inject, and any other arbitrary actions given that they are feasible within current technological limits. This would mean that the attacker _cannot_ break standard cryptographic primitives or correctly configured TLS channels @rfc8446_tls13_2018. 

#v(.5em)
#paragraph[Attempt Unauthorized Access.] We assume that attacker will attempt password guessing, OTP guessing, credential, and bearer-token theft.
#nick  address this with Argon2id password hashing with salting to prevent rainbow-table attacks @rfc9106_argon2_2021, TOTP-based MFA to make OTP guessing more challenging @rfc6238_totp_2011, session expiry and revocation to limit damage of token theft.

#v(.5em)
#paragraph[Partial Client-side Compromise] We accounted for two types of client-side adversaries: 1) an adversary presented on the user's device (e.g., malware) but has _limited_ system privilege, and 2) an adversary that was able to _temporarily_ gain access to the user's current cryptographic states or _permanent_ access to previous states. 
The former is addressed by sealing local secrets behind admin-privileged, keyring-backed encrypted storage; the latter is addressed through the post-compromise security and forward secrecy offered collectively by X3DH and Double Ratchet @x3dh_signal_2016 @double_ratchet_signal_2025.

#v(1em)
== Trust Assumptions<sec:trust>

#paragraph[Trust on First Use. ] We assume that the server follows the specified protocol and database logic faithfully during the _first interaction_. For example, when establishing with another user, the server is assumed to be trustworthy and provide authentic recipient identity key and prekey bundles @x3dh_signal_2016. It's worth nothing though, even if the server is malicious on first use, said inconsistency can still be detected through client-side fingerprints @x3dh_signal_2016; however, this serve more as a last resort than standard procedure, hence we cannot claim resistance.

#v(.5em)
#paragraph[Secure Cryptographic Primitives.] We assume that the security primitives used in this project are all correctly and securely implemented in the Python `Cryptography` library. This includes, namely, X25519, Ed25519, HKDF-SHA256, HMAC-SHA256, SHA-256, Argon2id, TOTP, and AES-256-GCM-SIV @rfc5869_hkdf_2010 @rfc9106_argon2_2021 @rfc6238_totp_2011 @rfc8452_aes_gcm_siv_2019. 

#v(.5em)
#paragraph[Secure OS Keyring.] We also assume that all OS default keyring are secure and trustworthy. Note, we explicitly detect and reject untrusted keyring backends, so our trust assumption is specifically narrowed to OS-default keyring implementations.

#v(.5em)
#paragraph[Secure Transport Layer.] Client should be able to securely authenticate into the intended server endpoint. We assume that TLS is correctly configured and deployed, such that client-server communication is protected against eavesdropping and MitM attacks @rfc8446_tls13_2018. 

#v(.5em)
#paragraph[Atleast One Uncompromised Client.] While we assumed in @sec:adversary  that attacker can compromise client secrets, it is limited to just one party. Our end-to-end confidentially requires that the tw communication endpoints are _not_ both compromised. Our forward secrecy and post-compromise security do _not_ defend against an attacker who can continuously control both parties. 

#v(1em)
== Out-of-scope Items

This section details the security statements that we do *_not_* claim. Following @sec:trust, the following out-of-scope items can be direclty inferred: 

#v(.5em)
- Fully malicious or compriomised server.
- Insecure cryptographic primitives or implementations.
- Insecure OS keyring implementations.
- Insecure TLS configuration or deployment.
- Continuous biparty client compromise.

#v(.5em)
We additional note these out-of-scope items that are not directly implied by our trust assumptions:
#v(.5em)
- Zero-knowledge privacy policy
- Side-channel attacks
- Denial-of-Service (DoS) attack
- Formal proof of the entire messenging stack. 



= ARCHITECTURE


== Trust Boundaries
Trust boundaries mark where data moves between components operating under different trust assumptions. We define the following components in our system architecture: 

#v(.5em)
- *Trusted Client*: hold plaintext & cryptographic states.
- *HbC Server*: relays ciphertext data (w/ metadata).
- *OS Keyring*: protects client secrets at rest.
- *Untrusted Network*: hostile transport environment.
- *Server Storage*: queue for ciphertext and metadata.
- *Client Storage*: encrypted client application states.
- *Peer Client*: the remote party in 1:1 communication.


#v(.5em)
Then, as shown in @fig:trust-boundaries, boundaries are defined as: 
#v(.5em)

- #paragraph[Trusted Client $<->$ OS Keyring] Client retrieves or stores root secrets across this boundary. We trust OS keyring for protecting secrets better than ordinary application storage.

#v(.5em)
- #paragraph[Trusted Client $<->$ Client Storage] Sensitive state must be encrypted before storage because the filesystem itself is not trusted with plaintext secrets.

#v(.5em)
- #paragraph[Trusted Client $<->$ Untrusted Network] Data leaving client, entering hostile communication environments. TLS ensures client-server transport confidentiality and integrity, while end-to-end encryption ensures client-peer secrecy beyond the server.

#v(.5em)
- #paragraph[Untrusted Network $<->$ HbC Server] Server receives traffic through hostile network channel. We trust it to follow transport protocols, relay and store data correctly, but do not trust with plaintext message contents. 

#v(.5em)
- #paragraph[HbC Server $<->$ Server Storage] Server requires backend storage for queued ciphertext (short-term) and public identity/prekeys (long-term). 

#v(.5em)
- #paragraph[Untrusted Network $<->$ Peer Client] Messages delivered to the remote endpoint cross the same hostile network environment. Same concerns as above.

#v(.5em)
- #paragraph[Peer Client $<->$ OS Keyring] The peer client also relies on its OS keyring. Same concerns as above.

#v(.5em)
- #paragraph[Peer Client $<->$ Client Storage] The peer client also relies on secure local storage. Same concerns as above.
#figure(
  placement: top,
  caption: [*Data Flow Diagram* with trust boundaries. Dashed borders delineate trust zones; bidirectional arrows show data flow across boundaries. A detailed walkthrough of the data flow is provided in @sec:dataflow.],
  cetz.canvas(length: 0.75cm, {
    import cetz.draw: *

    // Uniform layout constants
    let pad = 0.35          // zone border → label / content padding
    let gap = 0.5           // gap between trust zones
    let comp-sep = 1.3      // vertical center-to-center between components
    let comp-h = 0.55       // component box height
    let comp-w = 2.2        // default component box width

    // --- Helper: trust zone (dashed rectangle with label) ---
    let zone(p1, p2, label, clr) = {
      rect(p1, p2,
        stroke: (dash: "dashed", paint: clr.darken(20%), thickness: 0.7pt),
        fill: clr.lighten(93%),
        radius: 6pt,
      )
      content(
        (p1.at(0) + pad, p1.at(1) - pad + 0.1),
        anchor: "north-west",
        text(5pt, fill: clr.darken(30%), weight: "bold", label),
      )
    }

    // --- Helper: component box ---
    let comp(center, label, w: comp-w, h: comp-h) = {
      rect(
        (center.at(0) - w / 2, center.at(1) - h / 2),
        (center.at(0) + w / 2, center.at(1) + h / 2),
        stroke: 0.5pt + luma(100),
        fill: white,
        radius: 3pt,
      )
      content(center, text(5.5pt, label))
    }

    // --- Helper: bidirectional arrow ---
    let biarrow(from, to) = {
      line(from, to,
        stroke: 0.45pt + luma(80),
        mark: (end: ">", start: ">", size: 0.15),
      )
    }

    // ===== Trust Zones =====

    // Client Trust Zone (top)
    zone((0, 0), (8, -3.8), [Client Trust Zone], blue)

    // Untrusted Network Zone (middle)
    zone((0, -4.3), (8, -5.7), [Untrusted Zone], red)

    // Server Zone (bottom-left)
    zone((0, -6.2), (3.7, -9.0), [Server Zone (HbC)], orange)

    // Peer Trust Zone (bottom-right)
    zone((4.3, -6.2), (8, -10.3), [Peer Trust Zone], blue)

    // ===== Components =====

    // Client zone
    comp((2.2, -1.1), [OS Keyring])
    comp((5.8, -1.1), [Client Storage])
    comp((4, -2.7), [Trusted Client], w: 2.6)

    // Untrusted zone
    comp((4, -5.0), [Untrusted Network], w: 3.0)

    // Server zone
    comp((1.85, -7.1), [HbC Server])
    comp((1.85, -8.4), [Server Storage])

    // Peer zone
    comp((6.15, -7.1), [Peer Client])
    comp((6.15, -8.4), [Peer Keyring])
    comp((6.15, -9.7), [Peer Storage])

    // ===== Data-Flow Arrows =====

    // Within Client Zone
    biarrow((2.2, -1.4), (3.3, -2.4))   // Keyring <-> Client
    biarrow((5.8, -1.4), (4.7, -2.4))   // Storage <-> Client

    // Cross-boundary: Client <-> Network
    biarrow((4, -3.0), (4, -4.7))

    // Cross-boundary: Network <-> Server / Peer
    biarrow((2.8, -5.3), (1.85, -6.2))  // Network <-> Server
    biarrow((5.2, -5.3), (6.15, -6.2))  // Network <-> Peer

    // Within Server Zone
    biarrow((1.85, -7.4), (1.85, -8.1))

    // Within Peer Zone
    biarrow((6.15, -7.4), (6.15, -8.1))
    biarrow((6.15, -8.7), (6.15, -9.4))
  }),
)<fig:trust-boundaries>


#v(1em)
== Message Data Flow<sec:dataflow>
We detail here the message-delievery data flow assuming that a secure E2EE session has already been established between the two endpoints. For more details on pre-establishment protocols, please refer to @sec:protocol.

#v(.5em)
The key idea behind this data flow is that plaintext data _never_ leaves client runtime; once a message leaves the sender's active application context, it _must_ be already encrypted into our protected protocol data (following X3DH + Double Ratchet protocols). 


\ _*Step 1: Client Trust Zone*_
#v(.3em)

When the sender presses the send button, the *Trusted Client* first loads the conversation's current session state from *Client Storage*. This includes the active ratchet state, message counters, and any key material necessary for setting up the outbound message. Access to these local secrets is mediated by the *OS Keyring*. The message is still plaintext at this point, but it is safe, as it has not yet crossed any untrusted boundary (still within the _Client Trust Zone_).

#v(.5em)
Client builds outbound packets entirely inside the Client Trust Zone. Afterwhich, ratchet is advanced, fresh message key is derived, plaintext is padded (to reduce length leakage), and payload encrypted.
This yields a ciphertext payload plus some limited, non-sensitive delievery-related metadata. 

\ _*Step 2: Untrusted Zone*_
#v(.3em)

Now, the built packet is crossing the *Trusted Client* $<->$ *Untrusted Network* boundary and is being sent to the *HbC Server* over a TLS-protected transport channel. 


\ _*Step 3: Server Zone*_
#v(.3em)

The server can observe messages being sent, its recipient, as well as other routing-related metadata; however, it is virtually impossible for the server to decrypt the packet in any way. The only thing the server can do is relay brainlessly.
If the recipient is offline, the server performs store-and-forward by writing the protected packet into *Server Storage*. What is persisted there is the encrypted message body and the minimum metadata needed for later delivery, no recoverable plaintext whatsoever.

Once the recipient reconnects, the server forwards the stored packet back across the *Untrusted Network* toward the *Peer Client* via WebSocket. 
Upon receipt, the server securely erases the stored packet from *Server Storage* to minimize the risk of _"Harvest now, decrypt later"_ attacks.

\ _*Step 4: Peer Trust Zone*_
#v(.3em)
On the recipient side, the peer client loads its own local
session state, verifies that the incoming packet matches the expected session; it also handles any out-of-order or replay-sensitive conditions, which are all capabilities innately supported by Double Ratchet.
Then, it derives the corresponding receiving key to decrypt the ciphertext (or load from skipped key database). If verification succeeds, the plaintext is reconstructed and rendered to the user interface, all of which happening inside the peer's trusted runtime.


= PROTOCOL DESIGN<sec:protocol>
Our protocol is a layered design. TLD protects the most outer-layer client-server transprot channel @rfc8446_tls13_2018, 
X3DH allows establishment of a shared secret even when recipient is offline @x3dh_signal_2016. Double Ratchet continuously evolve via a KDF chain (Symmetric-Key Ratchet) to ensure forward secrecy, and resets the shared secret after every round of message exchange (DH Ratchet)
to ensure post-compromise security @double_ratchet_signal_2025. 
To further strengthen the security of our protocol, payloads are padded before encryption to reduce exact length leakage, following Signal's design @signal_ios_padding_2022. Any sensitive session states, keys are all sealed at rest using key material derived through HKDF, encrypted via AES-256-GCM-SIV, and guarded by OS keyring @rfc5869_hkdf_2010 @rfc8452_aes_gcm_siv_2019. 
This section details each of these in-depth.

== Session Establishment

Our session establishment uses *X3DH prekey model* @x3dh_signal_2016. 

#v(.5em)
#paragraph[Prerequisite.]
Each user device must maintain a long-term identity key ($"IK"$), together with a periodically replaced signed prekey ($"SPK"$), and a stock of one-time prekeys ($"OPK"_(1 dots N)$). Each of these key comes in as a private + public key pair. For example, $("IK"^"priv", "IK"^"pub")$ and $("OPK"_i^"priv", "OPK"_i^"pub")$. Each of these keys serve a unique but important purpose: 
#v(.5em)
- *_Identity Key ($"IK"$)_* : As the name suggests, this key is binded a specific user device, and represent its long-term identity. This is confirmation the legitmacy of the user's device. Peers can use this as the authoritative ID.
- *_Signed Prekey ($"SPK"$)_*: This key is _signed_ by the $"IK"$ and it allows us to verify the sender's identity without relying on the long-term identity key (which sacrifices forward secrecy). The $"SPK"$ is periodically replaced. 
- *_One-time Prekey ($"OPK"_i$)_*: This key, as the name suggests, is for one-time use only; hence why it comes in a stock. The $"OPK"$ aims to push forward secrecy to its absolute limit. Instead of relying on periodic resets, we force each X3DH key establishment to be ephemeral. 

#v(.5em)
For a receiver such as Bob, the server stores a _prekey bundle_ containing $"IK"_B^"pub"$, $"SPK"_B^"pub"$, a signature over $"SPK"_B^"pub"$ (produced with $"IK"_B^"priv"$), 
and optionally one available $"OPK"_(B,j)^"pub"$. The corresponding private keys never leaves Bob's client trust zone, as described in @sec:trust.

#v(.5em)
#paragraph[Procedure.]
When Alice initiates a session with Bob, she starts by fetching Bob's prekey bundle from the server. Before any key agreement, Alice verifies the signature on Bob's signed
prekey ($"SPK"$) using Bob's identity key ($"IK"$). This prevents silent swapping of arbitrary signed prekey that is not actually binded to Bob's trusted identity.

#v(.5em)
Alice then generates a fresh _ephemeral key_ pair $("EK"_A^"priv", "EK"_A^"pub")$ for this session establishment. Using her own local secrets together with Bob's published prekeys, she
computes the X3DH Diffie-Hellman values:
#v(.5em)
$
"DH"_1 &= "DH"("IK"_A^"priv", "SPK"_B^"pub")\
"DH"_2 &= "DH"("EK"_A^"priv", "IK"_B^"pub")\
"DH"_3 &= "DH"("EK"_A^"priv", "SPK"_B^"pub")\
"DH"_4 &= "DH"("EK"_A^"priv", "OPK"_(B,j)^"pub") "(if permitted)"
$

#v(.5em)
These values are concatenated and passed through a KDF to derive the initial shared secret:
#v(.5em)
$
"SK" = "KDF"("DH"_1 || "DH"_2 || "DH"_3 || "DH"_4)
$<eq:concat_dh>
#v(.5em)
where $"DH"_4$ (the one which uses $"OPK"$) is omitted if no one-time prekey was available, for example, due to Bob not being offline for too long and his $"OPK"$ depleted. 

After deriving the shared secret $"SK"$, Alice starts messaging Bob. During these initial messages, Alice would attach what we called an _"X3DH Initial Metadata"_, which contains all the information needed for Bob to reconstruct the same secret. This includes, namely, her $"IK"_A^"pub"$, her $"EK"^"pub"$, and information on which signed prekey and one-time prekey were used. The message payload itself is already encrypted using key material derived from $"SK"$, so even the
very first application message is protected.

When Bob eventually receives these _X3DH Initial Metadata_, he uses his local private keys to recompute the same Diffie-Hellman values from the opposite side (DH properties):
#v(.5em)
  $
  "DH"_1 &= "DH"("SPK"_B^"priv", "IK"_A^"pub") \
  "DH"_2 &= "DH"("IK"_B^"priv", "EK"_A^"pub") \
  "DH"_3 &= "DH"("SPK"_B^"priv", "EK"_A^"pub") \
  "DH"_4 &= "DH"("OPK"_(B,j)^"priv", "EK"_A^"pub")
  $

Thanks to symmetry of Diffie-Hellman, Bob derives the same $"SK"$ as Alice. At that point, both parties successfully and efficiently (compared to RSA) enter the same initial secure session state without _ever_ needing to transport the full, shared secret online. 

This design is what gives our system its asynchronous property. Bob does not need to be online during this whole setup process; he only needs to have published a valid prekey bundle in advance. At the same time, the server is limited to distributing public key material and relaying ciphertext. It cannot derive the shared secret unless it compromises the private keys stored only on client devices. Therefore, we successfully meet all requirements by the project, and went a step further. 

== Message Formats


  #v(.5em)
  #paragraph[Double Ratchet (DR).]
  For the very first round of encrypted messages in a conversation (before the recipient acknowledge receival), the protected payload is always accompanied by an _X3DH Initial Metadata_ described earlier. This includes Alice's identity public key, her ephemeral public key, and identifiers indicating which signed prekey and one-time prekey from Bob's bundle were used. 
  These metadata are necessary because Bob must reconstruct the same initial shared secret from his local private keys. 

  Then, once a session has been bootstrapped, subsequent messages are _no longer_ tie to X3DH metadata. Instead, each encrypted message carries a _Double Ratchet_ metadata
  @double_ratchet_signal_2025. 
  At a high level, this metadata contains:
  #v(.5em)
  - Sender's current DH ratchet public key
  - Current message number within the sending chain
  - Number of messages in the previous sending chain

  These fields are essential for when messages arrive out-of-order, either in the form of intra-chain out-of-order, or inter-chain out-of-order. Concretely, the current DH public key tells the receiver whether a new DH ratchet step has occurred. The current message number tells the receiver which message key
  within the active receiving chain should be derived. The previous-chain length allows the receiver to know how many skipped keys from the old chain may still need to be derived and
  cached when messages arrive out of order.

    #figure(
    caption: [Packet structure of (a) regular messages and (b) X3DH initial messages, featuring the _X3DH Initial Metadata_ discussed in @sec:protocol.],
    cetz.canvas(length: 1cm, {
      import cetz.draw: *

      let W = 7
      let H = 0.55
      let sgap = 0.05

      let ef = blue.lighten(90%)
      let rf = orange.lighten(88%)
      let bf = red.lighten(90%)
      let pf = yellow.lighten(80%)
      let nf = luma(230)

      let cell(x, y, w, h, body, fill: white, sz: 7pt) = {
        rect((x, -y), (x + w, -(y + h)), fill: fill, stroke: 0.4pt)
        content((x + w / 2, -(y + h / 2)), text(size: sz, body))
      }
      let brace(x, ys, ye, label) = {
        let m = (ys + ye) / 2
        line((x, -ys), (x - 0.12, -ys), stroke: 0.35pt)
        line((x - 0.12, -ys), (x - 0.12, -ye), stroke: 0.35pt)
        line((x, -ye), (x - 0.12, -ye), stroke: 0.35pt)
        content((x - 0.22, -m),
          text(size: 7pt, weight: "bold", fill: luma(30), label),
          anchor: "east")
      }
      let dim(s) = text(size: 6pt, fill: luma(60), s)

      // ── (a) Regular Message ──────────────────────────────
      let x0 = 0; let y = 0
      content((x0 + W / 2, -(y - 0.25)),
        text(weight: "bold", size: 7.5pt, [(a) Regular Message]))

      let es = y
      cell(x0, y, W * 0.5, H, [`sender_id`], fill: ef)
      cell(x0 + W * 0.5, y, W * 0.5, H, [`recipient_id`], fill: ef)
      y += H
      cell(x0, y, W * 0.4, H, [`conversation_id`], fill: ef, sz: 6.5pt)
      cell(x0 + W * 0.4, y, W * 0.3, H, [`packet_type`], fill: ef, sz: 6.5pt)
      cell(x0 + W * 0.7, y, W * 0.3, H, [`timestamp`], fill: ef, sz: 6.5pt)
      y += H
      brace(x0, es, y, [envelope])

      y += sgap
      let rs = y
      cell(x0, y, W, H, [`dh_ratchet_pub` #dim[(32 B)]], fill: rf)
      y += H
      cell(x0, y, W * 0.5, H, [`msg_num`], fill: rf)
      cell(x0 + W * 0.5, y, W * 0.5, H, [`prev_chain_len`], fill: rf)
      y += H
      brace(x0, rs, y, [ratchet\ header])

      y += sgap
      cell(x0, y, W, H * 0.6, [`x3dh_init_metadata`: `null`], fill: nf, sz: 6.5pt)
      y += H * 0.6

      y += sgap
      let ps = y
      cell(x0, y, W * 3 / 7, H, [`nonce` #dim[(12 B)]], fill: pf)
      cell(x0 + W * 3 / 7, y, W * 4 / 7, H, [`auth_tag` #dim[(16 B)]], fill: pf)
      y += H
      cell(x0, y, W, H, [`ciphertext` #dim[(variable)]], fill: pf)
      y += H
      brace(x0, ps, y, [encrypted\ payload])

      // ── (b) X3DH Initial Message ────────────────────────
      y += 0.7
      content((x0 + W / 2, -(y - 0.25)),
        text(weight: "bold", size: 7.5pt, [(b) X3DH Initial Message]))

      let es2 = y
      cell(x0, y, W * 0.5, H, [`sender_id`], fill: ef)
      cell(x0 + W * 0.5, y, W * 0.5, H, [`recipient_id`], fill: ef)
      y += H
      cell(x0, y, W * 0.4, H, [`conversation_id`], fill: ef, sz: 6.5pt)
      cell(x0 + W * 0.4, y, W * 0.3, H, [`packet_type`], fill: ef, sz: 6.5pt)
      cell(x0 + W * 0.7, y, W * 0.3, H, [`timestamp`], fill: ef, sz: 6.5pt)
      y += H
      brace(x0, es2, y, [envelope])

      y += sgap
      let rs2 = y
      cell(x0, y, W, H, [`dh_ratchet_pub` #dim[(32 B)]], fill: rf)
      y += H
      cell(x0, y, W * 0.5, H, [`msg_num`: `0`], fill: rf)
      cell(x0 + W * 0.5, y, W * 0.5, H, [`prev_chain_len`: `0`], fill: rf, sz: 6.5pt)
      y += H
      brace(x0, rs2, y, [ratchet\ header])

      y += sgap
      let bs2 = y
      cell(x0, y, W * 0.5, H, [`ik_pub` #dim[(id key)]], fill: bf)
      cell(x0 + W * 0.5, y, W * 0.5, H, [`ek_pub` #dim[(eph key)]], fill: bf)
      y += H
      cell(x0, y, W * 0.5, H, [`spk_id`], fill: bf)
      cell(x0 + W * 0.5, y, W * 0.5, H, [`opk_id`], fill: bf)
      y += H
      brace(x0, bs2, y, [X3DH Init\ metadata])

      y += sgap
      let ps2 = y
      cell(x0, y, W * 3 / 7, H, [`nonce` #dim[(12 B)]], fill: pf)
      cell(x0 + W * 3 / 7, y, W * 4 / 7, H, [`auth_tag` #dim[(16 B)]], fill: pf)
      y += H
      cell(x0, y, W, H, [`ciphertext` #dim[(variable)]], fill: pf)
      y += H
      brace(x0, ps2, y, [encrypted\ payload])
    }),
  ) <fig:packet-format>

  #v(.5em)

  == State Machine

  Our protocol is stateful. Simpler systems may treat each message as an isolated encryption event, but that approach cannot provide the
  same level of forward secrecy, post-compromise recovery, replay resistance, and asynchronous recovery that modern secure messengers require. In our design, each conversation evolves
  through a structured state machine whose transitions are driven by X3DH bootstrap events and Double Ratchet updates.

  #figure(
    placement: top,
    caption: [Session state machine. Rounded boxes are protocol states (matching the state paragraphs below); labeled edges are transitions. The _Active Ratcheting_ state contains two continuously operating ratchet mechanisms.],
    cetz.canvas(length: 0.7cm, {
      import cetz.draw: *

      // ── Palette (consistent with trust-boundary diagram) ──
      let sf   = blue.lighten(90%)         // state fill
      let ss   = blue.darken(20%)          // state stroke
      let rf   = red.lighten(90%)          // revoked fill
      let rs   = red.darken(20%)           // revoked stroke
      let af   = orange.lighten(88%)       // active sub-box fill
      let astk = orange.darken(10%)        // active sub-box stroke
      let ac   = luma(70)                  // arrow colour
      let lc   = luma(25)                  // label colour

      // ── Layout ──
      let cx    = 4.2                      // horizontal centre
      let sw    = 5.2                      // state width
      let sh    = 0.85                     // state height
      let act-h = 2.3                      // Active box height

      let y0 = 0         // Uninitialized
      let y1 = -2.5      // Bootstrap
      let y2 = -5.5      // Active (centre)
      let y3 = -8.8      // Revoked / Reset

      // ── Helper: state box ──
      let sbox(cy, label, w: sw, h: sh, fill: sf, stroke: ss) = {
        rect((cx - w/2, cy - h/2), (cx + w/2, cy + h/2),
          fill: fill, stroke: 0.55pt + stroke, radius: 5pt)
        content((cx, cy), text(6.5pt, weight: "bold", label))
      }

      // ── States ──
      sbox(y0, [Uninitialized State])
      sbox(y1, [Bootstrap State])

      // Active Ratcheting (larger box with sub-components)
      rect((cx - sw/2, y2 - act-h/2), (cx + sw/2, y2 + act-h/2),
        fill: sf, stroke: 0.55pt + ss, radius: 5pt)
      content((cx, y2 + act-h/2 - 0.32),
        text(6.5pt, weight: "bold", [Active Ratcheting State]))

      // Sub-boxes inside Active
      let sub-w = 2.1
      let sub-h = 0.72
      let sub-y = y2 - 0.15
      let lx-sub = cx - 0.12 - sub-w
      let rx-sub = cx + 0.12

      rect((lx-sub, sub-y - sub-h/1.5), (lx-sub + sub-w, sub-y + sub-h/1.7),
        fill: af, stroke: 0.35pt + astk, radius: 3pt)
      content((lx-sub + sub-w/2, sub-y + 0.08),
        text(5pt, weight: "bold", [SK Ratchet]))
      content((lx-sub + sub-w/2, sub-y - 0.17),
        text(4.5pt, fill: lc, [per-message key]))

      rect((rx-sub, sub-y - sub-h/1.5), (rx-sub + sub-w, sub-y + sub-h/1.7),
        fill: af, stroke: 0.35pt + astk, radius: 3pt)
      content((rx-sub + sub-w/2, sub-y + 0.08),
        text(5pt, weight: "bold", [DH Ratchet]))
      content((rx-sub + sub-w/2, sub-y - 0.17),
        text(4.5pt, fill: lc, [new DH exchange]))

      sbox(y3, [Revocation / Reset], fill: rf, stroke: rs)

      // ── Inter-state transitions ──
      // Uninit → Bootstrap
      line((cx, y0 - sh/2), (cx, y1 + sh/2),
        stroke: 0.45pt + ac, mark: (end: ">", size: 0.17))
      content((cx + 0.35, (y0 - sh/2 + y1 + sh/2) / 2),
        anchor: "west",
        text(6.5pt, fill: lc, [X3DH key agreement]))

      // Bootstrap → Active
      line((cx, y1 - sh/2), (cx, y2 + act-h/2),
        stroke: 0.45pt + ac, mark: (end: ">", size: 0.17))
      content((cx + 0.35, (y1 - sh/2 + y2 + act-h/2) / 2),
        anchor: "west",
        text(6.5pt, fill: lc, [X3DH $->$ Double Ratchet]))

      // Active → Revoked
      line((cx, y2 - act-h/2), (cx, y3 + sh/2),
        stroke: 0.45pt + ac, mark: (end: ">", size: 0.17))
      content((cx + 0.35, (y2 - act-h/2 + y3 + sh/2) / 2),
        anchor: "west",
        text(6.5pt, fill: lc, [Revocation / Reset]))

      // Revoked → Uninit (left-side return path)
      let lx = cx - sw/2 - 0.7
      line((cx - sw/2, y3), (lx, y3), stroke: 0.45pt + ac)
      line((lx, y3), (lx, y0), stroke: 0.45pt + ac)
      line((lx, y0), (cx - sw/2, y0),
        stroke: 0.45pt + ac, mark: (end: ">", size: 0.17))
      content((lx - 0.15, (y3 + y0) / 2), anchor: "east",
        text(6.5pt, fill: lc, [Persistence\ and Recovery]))

      // ── Self-loop on Active (send / receive transitions) ──
      let rx   = cx + sw/2 + 0.65
      let ry-t = y2 + 0.4
      let ry-b = y2 - 0.7
      line((cx + sw/2, ry-t), (rx, ry-t), stroke: 0.4pt + ac)
      line((rx, ry-t), (rx, ry-b), stroke: 0.4pt + ac)
      line((rx, ry-b), (cx + sw/2, ry-b),
        stroke: 0.4pt + ac, mark: (end: ">", size: 0.15))
      content((rx + 0.12, (ry-t + ry-b) / 2), anchor: "west",
        text(6.5pt, fill: lc, [Receive-side /\ Send-side\ Transition]))
    }),
  ) <fig:state-machine>

  #v(.5em)
  #paragraph[Uninitialized State.]
  Initially, two users may know of each other, but no secure session exists yet (see @fig:state-machine). In this state, the receiver has only published a valid prekey bundle to the server, while the initiator has
  not yet derived any shared secret with that peer. The system is therefore ready for session establishment, but not yet ready for ordinary encrypted messaging.

  #v(.5em)
  #paragraph[Bootstrap State.]
  Once Alice fetches Bob's prekey bundle and successfully computes the X3DH shared secret, the conversation enters a bootstrap state (@fig:state-machine). Here, the first root secret is already available
  locally, but Bob may not yet have reconstructed it. Alice can already send the initial protected message together with the X3DH Initial Metadata, while Bob remains one step behind until
  he receives and processes it. This state is what allows the system to be asynchronous.

  #v(.5em)
  #paragraph[Active Ratcheting State.]
  After Bob reconstructs the same shared secret, both parties enter the _Active Ratcheting State_ (the central state in @fig:state-machine). 
  From here on, the X3DH's purpose has been fulfilled and the shared secret is no longer needed.
  Specifically, the X3DH shared secret is immediately handed to Double Ratchet as the initial root key. From then on, every outbound message advances a _Symmetric-Key Ratchet_, which derives a fresh message key; during each turn of conversation a new DH ratchet public key is exchanged, and the session performs a _DH Ratchet_ step, resetting the _Symmetric-Key Ratchet_ @double_ratchet_signal_2025.
  This distinction is crucial:

  #v(.5em)
  - *_Symmetric-Key Ratchet_* gives us per-message key evolution, so compromising one message key does not expose other message keys in the same chain.
  - *_DH Ratchet_* gives us post-compromise recovery, because a fresh Diffie-Hellman exchange injects new entropy into the root secret and cuts off an attacker who only knows an older chain state.

  #v(.5em)
  #paragraph[Receive-side Transition.]
  Upon receiving message (the self-loop in @fig:state-machine), the client first inspects the Double Ratchet metadata. If the ratchet public key is unchanged, the message belongs to the current receiving chain, so the
  receiver derives keys forward until the stated message number is reached. If the ratchet public key has changed, the client recognizes that the peer has advanced the DH ratchet. It must
  then finalize the old receiving chain, derive and cache any skipped keys if necessary, mix the new DH output into the root key, and initialize a fresh receiving chain before decrypting
  the message.

  #v(.5em)
  #paragraph[Send-side Transition.]
  When sending, the client advances only its own sending chain unless it has previously received a fresh peer ratchet key. In that case, before sending the next message, it performs its
  side of the DH ratchet step, updates the root key, initializes a new sending chain, and attaches the new ratchet public key in the message metadata. This alternating process is what
  allows the ratchet to "take turns" strengthening the session after each round of communication.

  #v(.5em)
  #paragraph[Persistence and Recovery.]
  Because the protocol is stateful, the local client must persist session state carefully. This includes the root key, current sending / receiving chain states, message counters, peer
  ratchet public key, and skipped-message bookkeeping. Losing this state would make future packets undecryptable; leaking this state would weaken session security. Therefore, these values
  are stored only in encrypted form, protected by locally derived keys backed by the OS keyring @rfc5869_hkdf_2010 @rfc8452_aes_gcm_siv_2019.

  #v(.5em)
  #paragraph[Revocation / Reset.]
  A session may also leave the active state, as shown by the downward transition in @fig:state-machine. Examples include explicit logout, device removal, local state invalidation, or cryptographic inconsistency detection. In such cases, the
  session is considered no longer trustworthy, and a fresh X3DH establishment is required before new secure messaging can continue (the left-side return path in @fig:state-machine). This prevents silent continuation from corrupted or
  partially inconsistent state.

  == Replay Handling<sec:replay_handling>
   Under our _Network Attacker_ threat model (@sec:adversary), the adversary is free to capture ciphertext on the wire and re-inject it at any later time (i.e. replay attack). 
  Since we cannot trust server with maintaining a stateful sequence filter, replay rejection must be enforced entirely end-to-end and client-side. 
  We identified two types of replay attack that can occur: 
  + _Message-Layer Replay_: adversary duplicates and replays captured Double Ratchet ciphertext.
  + _Session-Bootstrap Replay_: adversary duplicates and replays captured X3DH init-bearing packet in an attempt to reset or desynchronize the session, potentially resulting in DoS
  We detail both below. 


  #v(.5em)
  #paragraph[1) Message-Layer Replay.]
  Fortunately, Double Ratchet is inherently immune to this type of attack.
  Replay at this layer is _structurally_ rejected by the Double Ratchet algorithm itself. 
  This is because each message key $"MK"_i$ is derived from a forward-only KDF chain: each key is derived by hasing the previous state; therefore, if the receiving KDF chain advanced past position $i$, the same $"MK"_i$ can no longer be recomputed from current state. 
  Therefore, duplicated old message *cannot* be decrypted, even if the client wants to. We call this the _one-time-use invariant_ of Double Ratchet. 

  #v(.5em)
  Out-of-order duplicates are handled by the same one-time-use invariant, but applied to skipped message keys. Recall that we sometimes need to skip ahead in the KDF chain if later packets arrived before older packets, necessitating temporary storage of skipped message keys. This does not, however, affect our replay protection, because the mechanism is invariant to order.
  Concretely, skipped keys are stored under $("dh"_"pub", n)$ and consumed via a _destructive_ `state.skipped.pop(...)` operation, so a second lookup for the same key returns nothing, structually preventing decryption. 
  The ratchet header is also bound into the AEAD associated data, which prevents an attacker from silently relabelling a replayed ciphertext to a fresh chain position without breaking AEAD verification. 

  #v(.5em)
  We further bound the storage parameters of skipped keys ($S_max = 1000$ per chain advance, $C_max = 5$ retained chains, 7-day TTL on skipped keys; see @tab:params) to ensure this storage cannot grow unboundedly in case of adversarial skip patterns (attacker intentionally causing skip, in an attempt to cause DoS). 

  #v(.5em)
  _TL;DR_: Replay protection at this layer is not implemented as a filter at all. *It is resistant by construction*: it is a direct consequence of one-time-key consumption plus AEAD-authenticated headers.

  #v(.5em)
  #paragraph[2) X3DH init replay.]
  Replay at this session-bootstrap layer is more subtle and deserves a closer look compared to Double Ratchet. 
  By design, our sender re-attaches the X3DH Initial Metadata to _every_ outbound message until the peer has proven receipt of a session key (persisted locally as `UnackedX3DHInitRow`). This is necessary because the very first init-bearing packet may be lost in transit, and if that occurs, the recipient will enver be able to recover the session.
  It is possible that the attacker can capture such an init packet and replay it multiple times, which will constantly reset the session if the recipient naively accepts every init as a fresh session, causing DoS. 

  #v(.5em)
  A naive but tempting approach is to keep track of a set of every init tuples it has ever processed, and reject any packet whose tuple is already in the set. This indeed kill replay, but also kills our aforementioned design (allowing the same init metadata to be repeated until the peer acknowledges).  

  #v(.5em)
  Therefore, we instead enforce this through *One-time Prekey (OTP) Single Use. * The server atomically deletes an OPK once someone claims it. From the recipient client's perspective, it destructively consumes the matching OPK stated in the sender's X3DH init metadata. Therefore, after first use, it is cryptographically infeasible to ever reconstruct the same X3DH shared secret anymore, even if the attacker replays the same packet with the same X3DH init metadata because: a) the server no longer holds the $"OPK"^"pub"$ and b) the client no longer holds $"OPK"^"priv"$. 
  

= CRYPTOGRAPHIC CHOICES
== Primitives
- *X25519.* For Diffie-Hellman end-to-end key agreement.
#v(.5em)
- *Ed25519.* Digital-signature primitive for X25519 keys.
- *HKDF-SHA256.* 
  + To derive X3DH shared secret from Equation @eq:concat_dh.
  + To evolve Double Ratchet RK after each DH step.
  + To utilize AEAD encryption key plus nonce.
  + To derive per-purpose local-encryption keys from a single OS-keyring-backed root secret @rfc5869_hkdf_2010.
- *HMAC-SHA256.* KDF primitive for DR chains. 
- *AES-256-GCM-SIV.* Default encryption primitive used widely. GCM-SIV variant for nouce-misue resistance compared to ordinary GCM. @rfc8452_aes_gcm_siv_2019.
- *Argon2id.* Main primitive for server-side password-hashing. Chosen due to being memory-hard @rfc9106_argon2_2021. 
#v(.5em)
- *TOTP.* For multi-factor authentication, instantiated with *HMAC-SHA1* exactly as in the TOTP standard and the Python `cryptography` implementation @rfc6238_totp_2011.
- *SHA-256.* Though not part of E2EE itself, SHA-256 is still used in various areas such as fingerprint.
- *CSPRNG.* Our implementation relies on OS-backed CSPRNG output for X3DH/ratchet key generation, Argon2 salts, TOTP secrets, bearer tokens, and local AEAD nonces. All other primitive above assumes high-quality randomness at key-generation time.

#v(.5em)

As mentioned before, in addition to primitives, we incorporated two higher-level cryptographic constructions: *X3DH* for asynchronous session establishment and *Double Ratchet* for continuous key evolution @x3dh_signal_2016 @double_ratchet_signal_2025. We additionally use *associated data* to authenticate protocol metadata without encrypting it, and *ISO 7816-4 style 0x80-then-zero padding* @signal_ios_padding_2022. These are not separate primitives in the same sense as X25519 or AES-GCM-SIV, but they are nevertheless cryptographically meaningful parts of the final design.



#{
  let sz = 8.3pt
  let rl = luma(60)
  let mid = 0.5pt + luma(160)
  let cat(body) = table.cell(colspan: 2, inset: (top: 4pt, bottom: 2pt, x: 0pt),
    text(size: sz, weight: "bold", style: "italic")[#body])
  let p(param, value) = (text(size: sz)[#param], text(size: sz)[#value])
  figure(
    placement: top,
    caption: [*Cryptographic Parameters.*],
    kind: table,
    supplement: [Table],
    table(
      columns: (auto, auto),
      align: (left, left),
      column-gutter: 8pt,
      inset: (x: 0pt, y: 2.4pt),
      stroke: none,

      table.hline(y: 0, stroke: 1.2pt + rl),
      table.header(
        text(weight: "bold", size: sz)[Parameter],
        text(weight: "bold", size: sz)[Value],
      ),
      table.hline(y: 1, stroke: 0.6pt + rl),

      // ── Authentication ──
      cat[Authentication],
      ..p[Argon2id salt $s$][16B],
      ..p[Argon2id hash length $h$][32B],
      ..p[Argon2id memory $m$][47 104 KiB @rfc9106_argon2_2021],
      ..p[TOTP secret length $K$][20B],
      ..p[TOTP digits $d$][6],
      ..p[TOTP time step $X$][30 s],
      ..p[TOTP window $w$][$plus.minus$1 step],
      ..p[TOTP hash $H$][HMAC-SHA-1 @rfc6238_totp_2011],
      ..p[Bearer token length $n_"tok"$][32B],
      ..p[Token store hash][SHA-256],

      // ── Key Agreement ──
      table.hline(stroke: mid),
      cat[Key Agreement (X3DH)],
      ..p[Ed25519 public key $"pk"_E$][32B],
      ..p[X25519 public key $"pk"_X$][32B],
      ..p[Bundle signature $"sig"_E$][64B],
      ..p[KDF hash $H$][SHA-256],
      ..p[KDF salt][32 bytes of `0x00`],
      ..p[KDF info][`VERACITY-X3DH`],
      ..p[KDF padding $F$][32 bytes of `0xff`],

      // ── Double Ratchet ──
      table.hline(stroke: mid),
      cat[Double Ratchet],
      ..p[Root KDF hash $H$][SHA-256],
      ..p[Root KDF output $L$][64B $arrow.r$ 32 B root + 32 B chain],
      ..p[Chain KDF msg-key constant $c_"mk"$][`0x01`],
      ..p[Chain KDF chain-key constant $c_"ck"$][`0x02`],
      ..p[Msg-key expand hash $H$][SHA-256],
      ..p[Msg-key expand output $L$][44B $arrow.r$ 32B AES + 12B nonce],
      ..p[Header size][40 B],
      ..p[Max skipped messages $S_max$][1 000],
      ..p[Max stored chains $C_max$][5],
      ..p[Skipped key TTL][7 d],
      ..p[Padding block $B_"pad"$][80B (following ISO 7816-4 @signal_ios_padding_2022)],

      // ── Storage & Prekeys ──
      table.hline(stroke: mid),
      cat[Storage & Prekeys],
      ..p[At-rest root key $K_"root"$][32B],
      ..p[At-rest purpose key $K_p$][32B],
      ..p[At-rest nonce $n$][12B],
      ..p[Sealed format][`v2:`$chevron.l$base64$chevron.r$],
      ..p[Signed prekey lifetime $T_"SPK"$][30 day],
      ..p[OPK pool size $N_"OPK"$][100],
      v(.0em),
      table.hline(stroke: 1.2pt + rl),
    )
  )
} <tab:params>

#v(.5em)
== Libraries
We use two security-related libraries: 
- The `cryptography` library #footnote[#link("https://github.com/pyca/cryptography")].
- The `keyring` library #footnote[#link("https://github.com/jaraco/keyring")].

#v(.5em)
Our cryptographic implementation relies entirely on the Python `cryptography` library; it provides us secure and reliable implementations of Ed25519, X25519, HKDF, HMAC, AES-GCM-SIV, Argon2id, and TOTP used across our client and server. 
The python `cryptography` library is amonst one of the most well-reviewed and widely-used cryptographic libraries in Python.
Therefore, this choice is a directly result of our trust assumption of _Secure Cryptographic Primitives_. 

#v(.5em)
Local secret sealing too relies on `cryptography` library, along with the Python *`keyring`* library. `keyring` stores the 32-byte root secret inside an OS-native secure backend (e.g., MacOS Keychain), whereas the actual encryption and decryption are performed by our own code through `cryptography`, using AES-256-GCM-SIV and HKDF-derived purpose keys.

#v(.5em)
We also explicitly reject insecure keyring backends. This is a subtle but important design choice: a system that encrypts local state but stores its root key in plaintext is merely an illusion of security. Our implementation fail-fast when no secure OS-backed keyring exists. This is an explicit design choice, not a bug—DoS is better than silent insecurity.

#v(.5em)
Also, it is worth noting that, for Argon2, we used the *OWASP recommended parameters* to make stolen password hashes materially more expensive to brute-force, while keeping registration and login still practical for the server @owasp_password_storage_cheat_sheet.


#v(.5em)
== Versions

At dependency level: 
- Client & server require  `cryptography >= 46.0.5`. 
- Client requires `keyring >= 25.6.0`.
These are all detailed in the `pyproject.toml` files in the codebases, in both `server/` and `client/`.

#v(.5em)
At protocol level: client-server transport uses TLS1.3 @rfc8446_tls13_2018. 


#let accent = rgb("#4E79A7")
#let accent_two = rgb("#59A14F")
#let accent_three = rgb("#E15759")
#let teal = rgb("#76B7B2")
#let soft = rgb("#EEF4F8")
#let soft_green = rgb("#EEF7EE")
#let stroke_c = rgb("#C9D6DF")
#let muted = rgb("#5F6B76")

#let stat-card(
  title,
  value,
  subtitle: none,
  fill_color: soft,
  border_color: stroke_c,
) = box(
  width: 100%,
  inset: 10pt,
  radius: 6pt,
  fill: fill_color,
  stroke: 0.6pt + border_color,
)[
  #text(size: 8pt, fill: muted)[#title]
  #v(3pt)
  #text(size: 16pt)[*#value*]
  #if subtitle != none [
    #v(2pt)
    #text(size: 7pt, fill: muted)[#subtitle]
  ]
]

#let hbar(
  label,
  value,
  max,
  width: 6.9cm,
  fill: accent,
  suffix: "",
) = grid(
  columns: (2.2fr, auto, auto),
  column-gutter: 8pt,
  align: (left, left, right),
  text(size: 8pt)[#label],
  box(
    width: width,
    inset: 0pt,
    radius: 3pt,
    fill: rgb("#F7F9FA"),
    stroke: 0.5pt + rgb("#D6E0E6"),
  )[
    #rect(
      width: width * value / max,
      height: 9pt,
      radius: 3pt,
      fill: fill,
      stroke: none,
    )
  ],
  text(size: 8pt)[*#value#suffix*],
)

#let paired-bars(
  title,
  left_label,
  left_value,
  right_label,
  right_value,
  max,
  left_fill: accent,
  right_fill: accent_two,
) = box(
  width: 100%,
  inset: 10pt,
  radius: 6pt,
  fill: white,
  stroke: 0.6pt + stroke_c,
)[
  #text(size: 8.5pt)[*#title*]
  #v(6pt)
  #hbar(left_label, left_value, max, fill: left_fill)
  #v(5pt)
  #hbar(right_label, right_value, max, fill: right_fill)
]

#let security-overview-panel() = box(
  width: 100%,
  inset: 10pt,
  radius: 6pt,
  fill: white,
  stroke: 0.6pt + stroke_c,
)[
  #text(size: 8.5pt)[*Controlled MITM review overview*]
  #v(6pt)
  #hbar("HTTP events", 66, 199, fill: accent)
  #v(5pt)
  #hbar("WebSocket events", 133, 199, fill: accent_two)
  #v(5pt)
  #hbar("Ciphertext preserved", 25, 25, fill: accent)
  #v(5pt)
  #hbar("No plaintext observed", 25, 25, fill: accent_two)
]

#let corpus-panel() = box(
  width: 100%,
  inset: 10pt,
  radius: 6pt,
  fill: white,
  stroke: 0.6pt + stroke_c,
)[
  #text(size: 8.5pt)[*Ciphertext-review corpus sizes*]
  #v(6pt)
  #hbar("First-contact control", 1, 5000, fill: accent)
  #v(5pt)
  #hbar("Length-sweep corpus", 700, 5000, fill: teal)
  #v(5pt)
  #hbar("Main steady-state corpus", 5000, 5000, fill: accent_two)
]

#let threshold-panel() = box(
  width: 100%,
  inset: 10pt,
  radius: 6pt,
  fill: white,
  stroke: 0.6pt + stroke_c,
)[
  #text(size: 8.5pt)[*SP 800-22 threshold summary*]
  #v(6pt)
  #hbar("Rows meeting threshold", 188, 188, fill: accent_two)
  #v(5pt)
  #hbar("Rows below threshold", 0, 188, fill: accent_three)
  #v(6pt)
  #text(size: 7pt, fill: muted)[
    The report states a minimum acceptable pass count of 11/13 for ordinary
    tests and 3/4 for random-excursions rows in the main corpus.
  ]
]


= SECURITY ANALYSIS<sec:analysis>

In this section, we analyze the security of our system. Specifically, we analyze it against each of the threat models described in @sec:adversary, and show that our system are resistant to all said adversaries. 

#v(.5em)
== Honest-but-Curious (HbC) Server
Under HbC model, the server attempts to sniff as much information as possible from the messages. Therefore, this threat model primarily concerns successful end-to-end encryption. Our system is resistant to such attack thanks to X3DH and Double Ratchet: 

#v(.5em)
#paragraph[E2EE encryption. ] E2EE is automatically guaranteed in any systems where the two endpoints hold a shared secret. This is definitely achieved in your setup, and in a much more secure manner compared to traditional key transport. 


#v(.5em)
== Network Attacker<sec:analysis:network_attacker>
Given that our message packets are end-to-end encrypted, it is impossible for network attackers to decrypt right away. Therefore, the main concerns are _Harvest now, decrypt later_ attack, post-compromise surveillance, and replay attack. 
#paragraph[Forward Secrecy (_Harvest Now, Decrypt Later_). ] This type of attack can actually occur in two manners: 1) harvest the secret exchange, and 2) harvest in-transit message packets. By capturing in-transit message packets, attackers can wait until they obtain the shared secret key to decrypt the message; by capturing the secret exchange, the attacker can obtain the secret key later, and in turn decrypt captured messages. 

#v(.5em)
- 1) _Secret Exchange Harvest_: *X3DH* addresses this. Traditional key transport approach _cannot_ defend against this, as it transmit the entire shared secret over the network, which is inevitably harvestable. Our X3DH key agreement algorithm, on the other hand, is naturally resistant to this attack, as it _does not_ share secrets over the network. X3DH uses the Diffie-Hellman (DH) algorithm, which allows both party to converge onto the same shared secret simply by sharing two temporary public keys. The private part of the keys are erased once X3DH completes. 
#v(.5em)
- 2) _Message Packet Harvest_: *Double Ratchet*'s Symmetric-Key Ratchet addresses this. Traditional static key approach risks exposing all messages once this static shared key got exposed. In Double Ratchet, a symmetric-key ratchet constantly derives new shared secrets by repeatedly hashing previous states, creating a KDF chain. Once a new state is derived, previous states are securely erased. This makes decrypting harvested message packets impossible, as the keys needed to decrypt have been deleted by the user. 

#v(.5em)
#paragraph[Post-Compromise Security.] Forward secrecy prevents the malicious attacker from decrypting old messages, but the attacker might still be able monitor all future messages. Consider the aforementioned symmetric-key ratchet: hash functions are one-way, making it impossible for attackers to recover old message keys; however, attackers can derive _all_ future secret states from now on (i.e., no post-compromise security). 
*Double Ratchet*'s Diffie-Hellman Ratchet addresses this. The DH Ratchet resets the KDF chain after every turn of message exchange. Utilizing RSA intuition, during each message turn, both parties exchange a new pair of $g^a$ and $g^b$, which they then computes a shared $g^(a b)$.
Therefore, in case the shared secret ever got leaked, malicious actors (e.g., the curious server) can only gain access to a limited window of plaintext message, which then quickly closes after a single turn of conversation due to KDF chain reset. 


#v(.5em)
== Attempt Unauthorized Access

As discussed earlier, we assume that attacker will attempt password guessing, OTP guessing, credential, and bearer-token theft.
#nick  address each of this carefully:
+ _Password Guessing_: *Argon2id* password hashing and salting addresses this. Hashing already makes rainbow-table attacks hard and database leaks safe. Argon2id takes this a step further by being memory-hard, thus making it more resistant to GPU and ASIC processors.
+ _OTP Guessing_: *Time-based one-time code* addresses this by resetting every 30 seconeds @rfc6238_totp_2011. Compared to other approaches, such as email-based OTP, which usually permits a 5-15 minute time window, TOTP is much stricter and thus resistant to brute-force guessing.
+ _Token Theft_: *Token revocation and expiry* addresses this by narrowing attacker's window of opportunity. 


#v(.5em)
== Partial Client-side Compromise
We accounted for two types of client-side adversaries: 1) an adversary presented on the user's device (e.g., malware) but has _limited_ system privilege, and 2) an adversary that was able to _temporarily_ gain access to the user's current cryptographic states or _permanent_ access to previous states. 
+ _Malware (w/ Limited Privilage)_: *OS Keyring* addresses this by protecting local storage 
+ _Secret State Access_: As mentioned in @sec:analysis:network_attacker, we address this through the post-compromise security and forward secrecy provided by X3DH and Double Ratchet @x3dh_signal_2016 @double_ratchet_signal_2025.


= TESTING <sec:testing>

To demonstrate that #nick works as a complete secure messaging system, perform an end-to-end live workflow with two users. The demonstration was organized into four phases corresponding to the major system capabilities:

#v(.3em)
1. Account registration and login with TOTP. 
2. Friend request showing working X3DH key agreement and session establishment
3. Messaging showing working Double Ratchet and offline queueing 
4. user-facing security behavior/feature such as unread counters, delivery state, timed self-destruct, and key verification / key-change warning handling.

#figure(image("demo/registration-dialog.png"), caption: [The registration dialog, asking for the user (\@alice) to register an account using an unique username, password, and password confirmation.])

#figure(image("demo/registration-qrcode.png"), caption: [The user (\@alice) is asked to enter the TOTP before she complete the registration workflow. Any user need to scan the QR code to add the TOTP provisioning URI to their password manager (for example, 1Password). Then they will enter the TOTP for the first time to finish the account registration.])

#figure(image("demo/friendship-establishment.png"), caption: [\@alice is trying to add \@bob as friend. \@bob accepted the friend request and sent the first regular message to \@alice. Note that \@alice is online and has read the message.])

#figure(image("demo/offline-queueing.png"), caption: [After \@alice and \@bob has chatted for a while, \@bob has to be offline for a while. Any subsequent messages sent by \@alice will be marked as 'sent', indicating these messages are successfully sent to the server, but are waiting in the queue. These messages will be delivered to \@bob once he goes back online.])


#figure(image("demo/delivery-state.png"), caption: [\@bob just went online. So \@alice's message will be delivered to \@bob. That message status changes to 'delivered', indicating that \@bob has received the message (but has not read it yet).])

#figure(image("demo/unread-counter.png"), caption: [On \@bob's side, he is just back, and he has not open \@alice's chat yet. There will be an unread counter indicating \@alice sent a message to him and he has not read it yet.])

#figure(image("demo/destruct-timer-update.png"), caption: [\@alice or \@bob updated the message destruct timer to 30 seconds. Any subsequent messages will adopt this destruct timer option and destruct themselves in 30 seconds.])

#figure(image("demo/message-destructed.png"), caption: [The message has been destructed after 30 seconds.])

#figure(image("demo/key-change-warning.png"), caption: [\@bob changed the device, so his fingerprint changes. Now \@alice is trying to send a message to him, but the message is rejected. Unless \@alice checks \@bob's new fingerprint and trust it, \@alice cannot send more message to \@bob.])

#figure(image("demo/key-change-confirmation.png"), caption: [Now \@alice is viewing \@bob's new fingerprint. She can verify this fingerprint with \@bob via other methods (for example, they can meet in person). \@alice can choose to trust, or not to trust \@bob's new identity. If she doesn't trust it, she can't send more message to \@bob. On the other hand, if she trust it, her client will update \@bob's new identity and notify the server, and she can send more messages to \@bob. Note that if \@bob has change the device and lost all contact data, \@alice has to send another friend request before sending any regular messages.])



The demonstration starts with two newly registered users. Both completing password + OTP login. #nick client then generates device identity material locally and uploaded the required prekey bundle, including signed prekeys and one-time prekeys. #nick uses industry leading technology and depends on device-bound identity and asynchronous prekey material rather than on a shared secret.

#v(.5em)
#paragraph[Contact establishment and first secure session.]
After account and device setup, one user sent a friend request and the other accepted it. We then initiated the first secure conversation as the demo exercised the X3DH-backed bootstrap path. This phase verifies that the system can move from zero shared state to an authenticated secure session using the normal application workflow.

#v(.5em)
#paragraph[Online messaging, offline queueing, and later delivery.]
We next exchanged encrypted messages while both users were online. To demonstrate asynchronous messaging, one user was then disconnected and the sender continued submitting encrypted message packets. These ciphertext packets were queued by the server and delivered after the recipient reconnected. This phase demonstrates that the deployed system supports server-mediated offline messaging without requiring the server to terminate end-to-end protection.

= EVALUATION<sec:evaluation>

#let test-gray = rgb("#F6F8FA")
#let test-gray-border = rgb("#D5DDE5")

== Overview

Our evaluation covers the two most significant trust boundaries of #nick: *Client-Server* and *Client-Client* boundary: 
#v(.5em)
- *Client-Server Branch*: evaluated through bounded formal verification using Temporal Logic of Actions+ (TLA+) and Alloy @jackson_alloy_2012 @kuppe2019tla.
- *Client-Client Branch*: evaluated through MITM interception of data and conduct statistical analysis using the statistical test suite NIST 800-22 @nist_sp800_22r1a_2010.
#v(.5em)
Collectively, they create a unified and coherent evaluation framework: server-side lifecycle correctness guaranteed by formal methods, and empirically verified peer-to-peer confidentiality by MITM + SP 800-22. 

#v(1em)
== *Client-Server Branch*

#figure(
  table(
    columns: (7em, 13em, 5em),
    inset: (x: 6pt, y: 2.7pt),
    stroke: (y: none, x: none),
    align: (left, center, right),

    table.hline(y: 0, stroke: 1.2pt),
    table.header(
      [*Object*],
      [*Property (_e.g., Invariants_)*],
      [*Tool*],
    ),
    table.hline(y: 1, stroke: 0.6pt),
    table.vline(x: 1, stroke: 0.6pt),
    table.vline(x: 2, stroke: 0.6pt),

    [*Session*], [accept $=>$ live-only], [TLA+],
    [*Session*], [revoke/expire absorb], [TLA+],
    [*Login*], [success $=>$ fresh sess], [TLA+],
    [*Login*], [failure $=>$ no sess], [TLA+],
    [*Rate limit*], [in-proc bounded], [TLA+],
    [*Act. device*], [$<=$1 per user], [Both],
    [*Curr. SPK*], [$<=$1 per device], [Alloy],
    [*OPK*], [single-use], [TLA+],
    [*OPK*], [claim oldest-first], [TLA+],
    [*Bundle*], [serve only if active+SPK], [TLA+],
    [*Dev. route*], [needs bound active sess], [TLA+],
    [*Activation*], [success $=>$ revoke siblings], [TLA+],

    table.hline(stroke: 1.2pt),
  ),
  caption: [Formal Verification Coverage]
)<tab:formal>




The Client-Server branch evaluates the server-side sub-systems that concerns authentication, session validity, device activation, and key-distribution decisions. This is _Server Zone_ discussed in @sec:trust that all clients rely on before secure messaging can even begin.
#v(.5em)
#paragraph[Question.] Does the server-side auth, session, and devicekey workflow preserve its intended safety properties across bounded executions?
#v(.5em)
#paragraph[Method.] We implemented various TLA+ modules checked with TLC (the model checker of TLA+) as well as an Alloy model complementing them by check structural  constraint (e.g. only one current signed prekey per device). A complete coverage summary is detailed in @tab:formal. 
#v(.5em)
#paragraph[Result.] TLC completed successfully on all TLA+ modules. Alloy model also completed successfully on the structural constraint model. Therefore, it can be confidently concluded that, within the given bounded state space, no security invariants were being violated. 
#v(.5em)
#paragraph[Interpretation.] Our Client-Server branch evaluation results  supports a clean claim: the server-side logic of #nick is implemented securely given our explored scope. Concretely, this means that the evaluated auth, session, device, and prekey transitions all behaved consistently and meeting intended security rules. Therefore, the server-side control plane behaves safely.

#v(1em)
== *Client-Client Branch*
The Client-Client branch evaluates the end-to-end confidentiality goal of the system. This is the central purpose of the entire project, and should thus be taken most seriously. 
Although messages are relayed by the server, the security claim is ultimate about the two peers: are message content remained protected client-to-client, even under hostile network environments? 

#v(.5em)
#paragraph[Question.]
  + Can our client-to-client encryption withstand Man-in-the-Middle (MITM) attack, and 
  + Do the ciphertext in-transit contain any detectable statistical fingerprint? Or equivalently, are the message payload indistinguishable from noise?
#v(.5em)
#paragraph[Method.]
  + We intercept and perform MITM attack real traffic via `mitmdump` and `mitmweb`. Specifically, we intentionally configure the client to route through a local MITM certificate via `SSL_CERT_FILE`; by doing so, we strip away any TLS encryption confounders. 
  + This therefore allows for running the NIST SP 800-22 Statistical Test Suite (STS) on the exposed message payload to identify the subtlest statistical fingerprints. Specifically, the following tests were performed: 
    #v(.5em)
    - *Freq: * Frequency (Monobit) Test
    - *BlkFreq: *Frequency Test within a Block
    - *Runs:* The Runs Test
    - *LRuns:* Longest-Run-of-Ones in a Block
    - *Rank:* Binary Matrix Rank Test
    - *FFT:* Discrete Fourier Transform (Spectral) Test
    - *NonOL:* Non-overlapping Template Matching
    - *OL:* Overlapping Template Matching Test
    - *Universal:* Maurer's _Universal Statistical_ Test
    - *Linear:* Linear Complexity Test
    - *Serial:* Serial Test
    - *Entropy:* Approximate Entropy Test
    - *Cumsum:* The Cumulative Sums (Cusums) Test
    - *RandExc:* Random Excursions Test
    - *RandExcVar:* Random Excursions Variant Test.
#v(.5em)
#paragraph[Results.] 
+ The traffic review analyzed 199 events (66 HTTP and 133 WebSocket events). Results reveal that _no_ plaintext chat  message were observed in the relayed flow, other than some insensitive metadatas. 
+ We further performed rigorous statistical test using the NIST 800-22 STS. Over one hundred $10^6$ bit long sequences were captured, totally over $1.04 times 10^8$ bits analyzed. As shown by @tab:sts, _all_ statistical test suites were passed, indicating that the the MITM intercepted data payloads does _not_ contain any detectable statistical fingerprints. 


  #figure(
    placement: top,
    table(
      columns: (7em, 3em, 3.5em, 5.5em, 6.5em, 5em),
      inset: (x: 5pt, y: 2.5pt),
      stroke: (y: none, x: none),
      align: (left, left, center, left, left, left),

      table.hline(y: 0, stroke: 1.2pt),
      table.header(
        [*Suite*],
        [*N*],
        [*Thresh.*],
        [*Pass*],
        [*$p$-value*],
        [*Verdict*],
      ),
      table.hline(y: 1, stroke: 0.6pt),
      table.vline(x: 1, stroke: 0.6pt),
      table.vline(x: 5, stroke: 0.6pt),

      [*Freq*],       [104], [99], [102],       [0.384],      [PASS],
      [*BlkFreq*],    [104], [99], [104],       [0.276],      [PASS],
      [*Runs*],       [104], [99], [103],       [0.575],      [PASS],
      [*LRuns*],      [104], [99], [103],       [0.978],      [PASS],
      [*Rank*],       [104], [99], [102],       [0.237],      [PASS],
      [*FFT*],        [104], [99], [103],       [0.798],      [PASS],
      [*NonOL*],      [104], [99], [100--104],  [1e-4--0.99], [PASS],
      [*OL*],         [104], [99], [104],       [0.049],      [PASS],
      [*Universal*],  [104], [99], [104],       [0.182],      [PASS],
      [*Entropy*],    [104], [99], [104],       [0.679],      [PASS],
      [*Serial*],     [104], [99], [103--104],  [0.33--0.76], [PASS],
      [*Linear*],     [104], [99], [103],       [0.851],      [PASS],
      [*Cumsum*],     [104], [99], [101--102],  [0.46--0.96], [PASS],
      [*RandExc*],    [67],  [63], [65--67],    [0.11--0.85], [PASS],
      [*RandExcVar*], [67],  [63], [64--67],    [0.01--0.90], [PASS],

      table.hline(stroke: 1.2pt),
    ),
    caption: [NIST results for 104 sequences of $10^6$ bits each ($alpha = 0.01$).],
  ) <tab:sts>


= FUTURE WORKS

In this project, we pushed beyond the project baseline requirements and implemented 1) *Advanced cryptographic algorithms* such as X3DH and Double Ratchet, 2) *Rigorous evaluation* by utilizing formal verifications (TLA+ and Alloy) as well as MITM interception of data payloads and analyzing them with the NIST 800-22 Statistical Test Suite @nist_sp800_22r1a_2010. However, several limitations and future work requires discussion. 

#v(.5em)
#paragraph[*Post-Quantum Security.*] While our system implements advanced algorithms (X3DH and Double Ratchet) that offers the highest attainable level of security assuming the hardness of the Elliptic Curve Diffie-Hellman problem (ECDH) under classical computational models, we did not account for _post-quantum security_. It is unlikely, though not impossible that, in the far future, quantum computing technology may advance to the point where even our current design can be compromised. One future work direction is to replace X3DH and Double Ratchet with _Post-Quantum Extended Diffie-Hellman_ (*PQXDH*) @kret2023pqxdh and *Triple Ratchet* which run a Double Ratchet and a Sparse Post-Quantum Ratchet in parallel @double_ratchet_signal_2025. 

#v(.5em)
#paragraph[*Multi-Device Synchronization.*] Our X3DH key agreement mainly concerns the asynchronous key agreement between two endpoints. However, the recipient user may have multiple devices, necessitating simultaneous initialization with all recipient devices; furthermore, both parties may undergo device deletion. X3DH is insufficient for this, and a future direction may be to implement Sesame algorithm @marlinspike2017sesame.

#pagebreak()
= REQUIREMENTS CHECKLIST<sec:checklist>


#v(.5em)
#paragraph[(R1) Registration] 

1. Users can register an account with a unique username. The server enforces this uniqueness. During registration, it first checks if the username existed. If so, a conflict error is returned. 
2. User passwords are not stored in plain text. Instead, they are hashed with Argon2id (based on OWASP recommened parameters @owasp_password_storage_cheat_sheet). Each user gets a randomly generated salt, which is included and stored in the PHC-formatted hash string.
3. A basic password rule is required. Passwords must be 8-128 characters long and include at least one letter, one number, and one symbol.
4. Both registration and login are rate-limited. The server currently uses an in-process fixed-window rate limiting method. Both registration and login are limited to 5 requests per 300 seconds. The rate limit key is based on `(username, client_ip)`, while registration currently uses only `client_ip`. If the limit is exceeded, the server rejects further requests and returns a _429 Too Many Requests_ error.
5. In addition, during registration, TOTP setup is mandatory. An extra verification step is in-place to prevent users from forgetting to save their OTP provisioning URI (for example, in a password manager), which could cause denial of service. For details about the login process and OTP-related flows, please refer to R2.

#v(.5em)
#paragraph[(R2) Login with Password + OTP] 

1. Users need to provide their username, password, and a 6-digit TOTP code to log in. 
2. The server creates a new session for each successful login, along with an access token returned to the user. Afterwards, all user requests requires an embedded access token. Upon log out, the session access token is revoked.
3. The server does not store the raw access token, but a SHA-256 hash of the token. The server verify the correctness of the token by hashing it and comparing it against the database. This mechanism ensures that even if the database is leaked, tokens are secretive.
4. A session is linked to a specific user device, and a token can only represent its creator. Messaging-related endpoints will require session information to identify the user, and a token.


#v(.5em)
#paragraph[(R3) Logout / session invalidation]
1. The user can choose to log out of their account. The server will be asked to revoke this session and invalidate the access token. Any further requests using this token will be rejected.
2. The server will also proactively check if a session is outdated. There is an `expires_at` field in each session, and the server will use this field to check if the session expires when a request comes.

#v(.5em)
#paragraph[(R4) Per-device identity keypair]
+ Each user device will generate *two* long-term identity keypairs: an Ed25519 signing keypair and an X25519 keypair for the actual X3DH key agreement. 
+ In addition to identity keys, user devices further generate and maintain a periodically updated Signed-prekey (SPK) and a bucket of One-time prekeys (OPK). 
+ The clients will upload the corresponding public materials to the server. These public materials are necessary for asynchronous initialization of X3DH sessions. In other words, it allows a user to request another user's prekey bundle and derive a shared secret, even if the recipient is _not_ online.
+ The corresponding private materials are stored in the client's local base. These materials never leave the client's trusted zones (see @sec:trust). These private materials are encrypted at-rest.

#v(.5em)
#paragraph[(R5) Fingerprint / verification UI]
1. In our implementation, the client provides a fingerprint for each contact (i.e., device identity), including the logged-in user itself. The fingerprint is computed based on `device_id`, device identity signing public key, and device identity Diffle-Hellman public key.
2. The UI allows users to view both their own fingerprint and a contact's fingerprint, and also provides a QR code to support out-of-band verification, for example, they can meet in person to verify each other's fingerprint.

#v(.5em)
#paragraph[(R6) Key change detection] 
1. The client will record each contact's last-trusted device identity. The server maintains a mapping that records which device of a recipient is trusted by a given sender.
2. When the recipient's identity changes (this may happen when they change their device or reset their local database), the server rejects to forward messages and will notify the sender. The sender will receive a UI dialog showing the recipient's new fingerprint and asking the user whether to trust it. Before trusting the new fingerprint, no message are allowed to send. 
3. Once marked trusted, the new identity is recorded as the 'latest trusted identity' and the previous identity will be obsolete. The server will also update the corresponding mapping records. Finally, a new X3DH session will be initialized.
4. Note that we have realized that the server may be compromised. However, both X3DH and Double Ratchet protect the end-to-end messages cannot be exposed to server, so we only need to consider the peer's identity. The mechanisms described above are just designed to defend against a compromised or malicious peer.

#v(.5em)
#paragraph[(R7) Secure session establishment]
1. We use X3DH (Extended Triple Diffie-Hellman) for shared secret agreement.
2. Once a shared secret is bootstrapped via X3DH, subsequent secret derivation are delegated to Double Ratchet. Specifically, the shared secret acts as the initial root key for the KDF chain generated by Double Ratchet.
3. The details of X3DH and the Double Ratchet are described in earlier sections.

#v(.5em)
#paragraph[(R8) Message encryption and authentication]
+ Message content is protected by the Double Ratchet, which derives a _unique_ message key for _every_ single message. These keys are then used by AES-256-GCM-SIV for encryption and authentication. We chose AES-256-GCM-SIV for two reasons: 
  + It prevents nounce-misuse, which adds an extra layer of security in-depth.
  + It offers AEAD, which ensures associated data (AD) integrity. Any modification to either the ciphertext or the AD will fail-fast.
+ Before encryption, the plaintext is padded using ISO/IEC 7816-4 padding, which significantly reduces the risk of information leakage through message length.

#v(.5em)
#paragraph[(R9) Replay protection / de-duplication] As mentioned in @sec:replay_handling, the Double Ratchet algorithm is naturally replay-robust. Deduplication is also implicitly handled by Double Ratchet as secret states update after every message; thus old, duplicated messages cannot be decrypted, be it benign or malicious.

#v(.5em)
#paragraph[(R10) TTL / expiration policy]
1. Each message includes a `ttl` and an `expires_at` field, and once the `expires_at` time is reached, the message is immediately deleted from both the UI and the database.
2. After deleting a message, the client immediately looks for the next message that needs to be deleted and sets a timer to remove it when the time is reached.
3. If either party updates the destruct timer, then any messages sent afterward by either side will use the new `ttl` value, and the `expires_at` field will be calculated based on the send time; both sides will delete these messages when their `expires_at` time is reached.

#v(.5em)
#paragraph[(R11) Client deletion behavior]
1. Please refer to R11.
2. Deletion on the client happens simultaneously in both the UI and the database, so messages to be deleted are removed from memory and disk almost instantly, with virtually no delay in between.

#v(.5em)
#paragraph[(R12) Server storage behavior (best-effort)] The server does not store any messages except those that must be held when the recipient is offline.

#v(.5em)
#paragraph[(R13) Friend request workflow] User can send friend request by the recipient's username. We designed a complete friend request workflow and even considered various edge cases, such as whether the users are already contacts or are blocked. Specifically, we considered the following cases:
1. The friend request sender can send friend requests to others. If the recipient is not in the sender's contact list, the first message will automatically be a friend request message.
2. If the two parties are not yet contacts, after sending a friend request, the sender can choose to cancel it, while the recipient can choose to accept, decline, or block the sender. Before the recipient accepts or declines, or the sender cancels, neither party can send any other messages.
3. If the recipient is already a contact of the sender, both sides will receive the same prompt as stated in 2). If the recipient declines the friend request, they will remove the sender from contacts.
4. If the sender has blocked the recipient, they cannot send a friend request to them.
5. If the recipient has blocked the sender, the sender's friend request will be discarded immediately. Any attempts to send or cancel the request will not be visible to the recipient, and the sender will not know they have been blocked, though they may wonder why their request never receives a response.
6. The sender's messages may be rejected, so they can try sending a friend request to reestablish the contact relationship, even if the recipient is in their contact list.
7. If the recipient's device identity changes for some reason, the sender may need to reestablish the friendship, but the sender might not be able to create it again. This is a necessary trade-off made for security reasons.
8. A user is not allowed to send a friend request to themselves.


#v(.5em)
#paragraph[(R14) Request lifecycle] Please refer to R13.

#v(.5em)
#paragraph[(R15) Blocking / removing]
1. Messages from blocked users are not received and are instead discarded.
2. The sender is notified that their message was rejected, but they are not informed whether they were removed as a contact or blocked.
3. The sender may try to send a friend request. However, if the recipient has blocked the sender, the friend request will also be discarded. Please refer to R13.

#v(.5em)
#paragraph[(R16) Default anti-spam control] Before the friend request is accepted, the sender can send only one message.
1. If there is a pending state, the sender is not allowed to send more messages.
2. Even if additional messages are sent, the receiver will discard them.

#v(.5em)
#paragraph[(R17) Minimum delivery states]
1. A message is considered sent once it reaches the server. Messages that are queued on the server (because the recipient is offline) or can be delivered directly to the recipient are both considered sent.
2. If the message does not reach the server (for example, due to a network issue between the sender and the server), it will be marked as send failed.
3. Only messages that are actually delivered to the recipient and acknowledged with a `DeliveryAckEnvelope` will be marked as delivered.
4. Messages that are rejected by the server due to a change in the recipient’s device identity that the sender has not trusted will be marked as server refused.
5. Friend requests do not display a message status.

#v(.5em)
#paragraph[(R18) Define "Delivered" semantics] Please refer to R17.

#v(.5em)
#paragraph[(R19) Metadata disclosure statement]
1. Friend requests, regular messages, delivery acks, read acks, and destruct timer updates are all wrapped in a unified `Envelope` data structure, and the `Envelope` as a whole is encrypted by the Double Ratchet, so the server cannot see the actual content or meaning of the messages.
2. The server can only access some necessary metadata, such as the usernames of the sender and recipient, whether the recipient is currently online, whether the sender's message should be queued for delivery when the recipient comes online, and whether the recipient has come back online and is attempting to fetch messages from the queue.
3. Based on timing, the server may also be able to infer some information about delivery and read acks, but this is unavoidable.

#v(.5em)
#paragraph[(R20) Offline ciphertext queue]
1. When the sender sends a message to the recipient, the server first checks whether the recipient is online.
2. If the recipient is online, the message can be pushed directly to them via WebSocket, and the server neither stores nor queues the message.
3. If the recipient is offline, the server queues the message payload (which has already been encrypted on the sender's side and cannot be read by the server) and delivers it when the recipient comes online.
4. When the recipient comes online and connects to `/ws/packets`, the server first sends all queued offline packets in order, and then marks that connection as an active online connection for the recipient.
5. Queued packets are immediately deleted once received by the recipient. The server performs a secure erase of the queued packets via the `PRAGMA secure_delete` and `PRAGMA journal_mode = DELETE` flag in SQLite. Without this, the database only marks queued packets as deletion but never actually erase it from the disk, thus increasing the attack surface of _Harvest now, Decrypt later_ attacks. 
6. Each offline packet should record which active device it is intended for. If the recipient changes devices (i.e., the active device identity changes), these packets will be discarded without notifying either the sender or the recipient.

#v(.5em)
#paragraph[(R21) Retention and cleanup]
1. An uncompromised server does not retain messages that can be delivered immediately. It only stores messages that must wait for the recipient to come online.
2. The server has no knowledge of the message payload, so it cannot know whether the message has a self-destruct timer. All logic related to message self-destruction is handled entirely on the sender and recipient clients.


#v(.5em)
#paragraph[(R22) Duplicate/replay robustness] As mentioned in @sec:replay_handling, the Double Ratchet algorithm is naturally replay-robust. Deduplication is also implicitly handled by Double Ratchet as secret states update after every message; thus old, duplicated messages cannot be decrypted, be it benign or malicious.


#v(.5em)
#paragraph[(R23) Conversation list] The main window will display all recent contacts, regardless of whether a friendship has been established, along with their corresponding conversations.

#v(.5em)
#paragraph[(R24) Unread counters]
1. Messages that are delivered but not yet read (i.e., no `ReadAckEnvelope` has been sent back to sender) will be counted.
2. A sender's friend request message is counted as an unread message as long as it has not been accepted, rejected, or blocked.

#v(.5em)
#paragraph[(R25) Paging / incremental loading]
1. Our UI and database both use pagination. Each request retrieves only `CHAT_PAGE_SIZE` messages at a time, with a default value of 50.
2. When the user needs to load more messages (i.e., they have scrolled to the top of the chat), a “Load more messages” button is shown. Clicking this button fetches and displays an earlier set of `CHAT_PAGE_SIZE` messages from the database.
