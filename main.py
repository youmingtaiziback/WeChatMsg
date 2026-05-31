import sys

from PyQt5.QtWidgets import QApplication

import app.DataBase.data as DB
from app.Ui import decrypt, mainview


class ViewController:
    def __init__(self):
        self.view_main_window = None
        self.view_decrypt = None

    def load_decrypt_view(self):
        """Open the main window directly when the database is ready; otherwise show decrypt view."""
        if DB.is_db_exist():
            self.load_main_window()
            return

        self.view_decrypt = decrypt.DecryptControl()
        self.view_decrypt.DecryptSignal.connect(self.load_main_window)
        self.view_decrypt.show()
        self.view_decrypt.db_exist()

    def load_main_window(self, username=''):
        """Open chat main window."""
        username = username or ''
        self.view_main_window = mainview.MainWinController(username=username)
        self.view_main_window.setWindowTitle("Chat")
        self.view_main_window.username = username
        self.view_main_window.show()


if __name__ == '__main__':
    app = QApplication(sys.argv)
    view = ViewController()
    view.load_decrypt_view()
    sys.exit(app.exec_())
