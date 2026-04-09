from controllers.contacts_controller import ContactsController
from controllers.messaging_controller import MessagingController
from gui.main_window import MainWindow
from protocol.messaging_protocol import MessagingProtocol
from services.blocking_service import BlockingService
from services.contacts_service import ContactsService
from services.friend_request_service import FriendRequestService
from services.message_destruction_service import MessageDestructionService
from services.messaging_service import MessagingService
from services.recent_contact_service import RecentContactService
from storage.contact_store import ContactStore
from storage.envelope_store import EnvelopeStore
from storage.pending_peer_relationship_store import PendingPeerRelationshipStore
from storage.recent_contact_store import RecentContactStore


class MainWindowController:
    def __init__(
        self,
        logged_in_username: str = "",
        contacts_controller: ContactsController | None = None,
        messaging_controller: MessagingController | None = None,
    ) -> None:
        self._logged_in_username = logged_in_username
        shared_protocol = MessagingProtocol(logged_in_username=logged_in_username)
        shared_contact_store = ContactStore()
        shared_pending_peer_relationship_store = PendingPeerRelationshipStore()
        shared_recent_contact_store = RecentContactStore()
        shared_envelope_store = EnvelopeStore()
        blocking_service = BlockingService(logged_in_username=logged_in_username)
        contacts_service = ContactsService(
            logged_in_username=logged_in_username,
            protocol=shared_protocol,
            contact_store=shared_contact_store,
            pending_peer_relationship_store=shared_pending_peer_relationship_store,
        )
        recent_contact_service = RecentContactService(
            logged_in_username=logged_in_username,
            recent_contact_store=shared_recent_contact_store,
        )
        messaging_service = MessagingService(
            logged_in_username=logged_in_username,
            messaging_protocol=shared_protocol,
            blocking_service=blocking_service,
            envelope_store=shared_envelope_store,
            contact_store=shared_contact_store,
            recent_contact_service=recent_contact_service,
        )
        friend_request_service = FriendRequestService(
            logged_in_username=logged_in_username,
            messaging_protocol=shared_protocol,
            blocking_service=blocking_service,
            envelope_store=shared_envelope_store,
            contact_store=shared_contact_store,
            pending_peer_relationship_store=shared_pending_peer_relationship_store,
            recent_contact_service=recent_contact_service,
        )
        message_destruction_service = MessageDestructionService(
            logged_in_username=logged_in_username,
            envelope_store=shared_envelope_store,
        )
        self.contacts_controller = contacts_controller or ContactsController(
            logged_in_username=logged_in_username,
            contacts_service=contacts_service,
            blocking_service=blocking_service,
        )
        self.messaging_controller = messaging_controller or MessagingController(
            logged_in_username=logged_in_username,
            messaging_service=messaging_service,
            friend_request_service=friend_request_service,
            message_destruction_service=message_destruction_service,
            recent_contact_service=recent_contact_service,
            contacts_service=contacts_service,
            blocking_service=blocking_service,
        )
        self.main_window: MainWindow | None = None

    def bind(self, main_window: MainWindow) -> None:
        self.main_window = main_window
        self.main_window.set_logged_in_username(self._logged_in_username)
        self.contacts_controller.set_open_chat_for_contact_handler(self.messaging_controller.open_chat_with_contact)
        self.contacts_controller.bind(main_window)
        self.messaging_controller.bind(main_window)
