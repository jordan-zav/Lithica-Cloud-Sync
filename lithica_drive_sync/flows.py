# Copyright (c) 2026 Jordan Zavaleta
# This file is part of lithica-cloud-sync.
# lithica-cloud-sync is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

from concurrent.futures import CancelledError, ThreadPoolExecutor
from threading import Event

from .oauth import refresh_access_token


def submit(operation, *args):
    worker = ThreadPoolExecutor(max_workers=1)
    try:
        return worker.submit(operation, *args)
    finally:
        worker.shutdown(wait=False)


def connect_and_list(authorize, config, drive):
    token = authorize(config)
    projects = drive.list_projects(token.access_token)
    return token, projects

def login_and_list(login, config, drive):
    token, projects = connect_and_list(login.authorize, config, drive)
    return token, projects, drive.account_email(token.access_token)


class Transfer:
    """No widgets or QGIS authentication calls in the worker."""

    def __init__(self, remote=None, local=None):
        self.remote = remote
        self.local = local
        self.cancelled = Event()
        self.progress = ("task_list" if remote is None else "task_download", 0, 0)

    def report(self, done, total, stage="task_download"):
        if self.cancelled.is_set():
            raise CancelledError()
        self.progress = (stage, done, total)

    def run(self, sync, token, config, protected):
        from .rasters import prepare_mapper_rasters

        refreshed = None
        if config is not None:
            self.report(0, 0, "refreshing")
            refreshed = token = refresh_access_token(config, token.refresh_token)
        if self.remote is None:
            self.report(0, 0, "task_list")
            drive = sync.drive_client
            projects = drive.list_projects(token.access_token)
            return refreshed, projects, drive.account_email(token.access_token)
        project = self.local
        if project is None:
            self.report(0, self.remote.size)
            project = sync.download_project(token.access_token, self.remote,
                                            progress=self.report, protected=protected)
        elif not project.geopackage.is_file():
            raise FileNotFoundError("local_missing")
        self.progress = ("saving", 0, 0)
        prepare_mapper_rasters(project)
        return refreshed, project, None
