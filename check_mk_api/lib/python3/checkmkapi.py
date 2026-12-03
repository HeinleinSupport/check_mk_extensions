#!/usr/bin/env python3
# -*- encoding: utf-8; py-indent-offset: 4 -*-

#
# (C) 2021 Heinlein Support GmbH
# Robert Sander <r.sander@heinlein-support.de>
#

# https://docs.checkmk.com/latest/en/rest_api.html
# 

"""API-Wrapper for the CheckMK 2.0 REST API and the Multisite API (Views)"""

import requests
import warnings
import os
import json
import time
import json
from ast import literal_eval
from pprint import pprint
from typing import Any, Dict, List, Mapping, Tuple
from collections.abc import Callable
from pathlib import Path
from requests.auth import HTTPBasicAuth

__version__ = "6.4.2"

RESTResultType = Tuple[Any, str, requests.Response]
APIResultType = Tuple[Any, str]

def _check_mk_url(url: str) -> str:
    """ adds trailing check_mk path component to URL """
    if url[-1] != '/':
        url += '/'
    if not url.endswith('check_mk/'):
        url += 'check_mk/'
    return url

def _site_url() -> str | None:
    urldefault = None
    if os.environ.get('HOME', 'a') == os.environ.get('OMD_ROOT', 'b'):
        from cmk.ccc.site import get_omd_config
        siteconfig = get_omd_config(Path(os.environ.get('OMD_ROOT', "")))
        urldefault = 'http://%s:%s/%s' % (siteconfig['CONFIG_APACHE_TCP_ADDR'],
                                          siteconfig['CONFIG_APACHE_TCP_PORT'],
                                          os.environ['OMD_SITE'])
    return urldefault

def _site_creds(username: str | None = None) -> Tuple[str | None, str | None]:
    password = None
    if os.environ.get('HOME', 'a') == os.environ.get('OMD_ROOT', 'b'):
        import cmk.utils.paths
        if not username:
            username = 'automation'
        password = open(
            os.path.join(
                cmk.utils.paths.var_dir,
                'web',
                username,
                'automation.secret')).read().strip()
    return username, password

class CMKRESTAPI():
    def __init__(self, site_url: str | None =None, api_user: str | None =None, api_secret: str | None =None, verify_ssl: bool=True):
        """Initialize a REST-API instance. URL, User and Secret can be automatically taken from local site if running as site user.

        Args:
            site_url: the site URL
            api_user: username of automation user account
            api_secret: automation secret

        Returns:
            instance of CMKRESTAPI
        """
        if not site_url:
            site_url = _site_url()
        if not site_url:
            raise RuntimeError("site_url is not specified")
        if not api_secret:
            api_user, api_secret = _site_creds(api_user)
        self._api_url = '%sapi/1.0' % _check_mk_url(site_url)
        self._session = requests.session()
        self._session.verify = verify_ssl
        self._session.headers['Authorization'] = f"Bearer {api_user} {api_secret}"
        self._session.headers['Accept'] = 'application/json'
        self._session.headers['User-Agent'] = f'check_mk_api/{__version__}'

    def _check_response(self, resp: requests.Response) -> RESTResultType:
        if resp.content:
            try:
                data = resp.json()
            except json.decoder.JSONDecodeError:
                data = resp.content
        else:
            data = {}
        etag = resp.headers.get('ETag', '').strip('"')
        return data, etag, resp

    def _get_url(
            self,
            uri: str,
            etag: str | None = None,
            data: Mapping[str, Any] = {},
        ) -> RESTResultType:
        return self._check_response(
            self._session.get(
                f"{self._api_url}/{uri}",
                params=data,
                allow_redirects=False,
            )
        )

    def _get_absolute_url(self, url: str, etag: str | None = None, data: Any = {}) -> RESTResultType:
        return self._check_response(
            self._session.get(
                url,
                params=data,
                allow_redirects=False,
            )
        )

    def _post_url(self, uri: str, etag: str | None = None, data: Any = {}) -> RESTResultType:
        headers={
            "Content-Type": 'application/json',
        }
        if etag:
            headers['If-Match'] = etag
        return self._check_response(
            self._session.post(
                f"{self._api_url}/{uri}",
                json=data,
                headers=headers,
                allow_redirects=False,
            )
        )

    def _put_url(self, uri: str, etag: str | None = None, data: Any = {}) -> RESTResultType:
        headers={
            "Content-Type": 'application/json',
        }
        if etag:
            headers['If-Match'] = etag
        return self._check_response(
            self._session.put(
                f"{self._api_url}/{uri}",
                json=data,
                headers=headers,
                allow_redirects=False,
            )
        )

    def _delete_url(self, uri: str, etag: str | None = None, data: Any = None) -> RESTResultType:
        headers={
            "Content-Type": 'application/json',
        }
        if etag:
            headers['If-Match'] = etag
        return self._check_response(
            self._session.delete(
                f"{self._api_url}/{uri}",
                headers=headers,
                allow_redirects=False,
            )
        )

    def _request(
            self,
            method: Callable[[str, str | None, Any], RESTResultType],
            uri: str,
            ok_code: int | List[int] = 200,
            etag: str | None = None,
            data: Any = None
        ) -> APIResultType:

        if isinstance(ok_code, int):
            ok_code=[ok_code]
        data, etag, resp = method(uri, etag, data)
        if resp.status_code in ok_code:
            return data, etag
        pprint(data)
        resp.raise_for_status()
        return None, ""


#   .--Folder--------------------------------------------------------------.
#   |                     _____     _     _                                |
#   |                    |  ___|__ | | __| | ___ _ __                      |
#   |                    | |_ / _ \| |/ _` |/ _ \ '__|                     |
#   |                    |  _| (_) | | (_| |  __/ |                        |
#   |                    |_|  \___/|_|\__,_|\___|_|                        |
#   |                                                                      |
#   +----------------------------------------------------------------------+
#   |                                                                      |
#   '----------------------------------------------------------------------'
#.

    def create_folder(self, title: str, parent: str, name: str|None=None, attributes={}) -> APIResultType:
        """Adds a folder to a parent folder.

        Args:
            title: The folder title as displayed in the user interface.
            parent: The folder in which the new folder shall be placed in. The root-folder is specified by '/'.
            name: The filesystem directory name (not path!) of the folder. No slashes are allowed. Will be deduced from the title if not specified.

        Returns:
            (data, etag)
            data: folder's data
            etag: current etag value
        """
        params={
                'title': title,
                'parent': parent,
                'attributes': attributes,
        }
        if name:
            params['name'] = name
        return self._request(
            self._post_url,
            "domain-types/folder_config/collections/all",
            data=params,
        )

    def get_folder(self, folder: str, show_hosts: bool=False) -> APIResultType:
        """Gets a single folder

        Args:
            folder: The path of the folder being requested.
            show_hosts: When True, all hosts that are stored in this folder will also be shown.

        Returns:
            (data, etag)
            data: folder's data
            etag: current etag value
        """
        folder = folder.replace('/', '~')
        return self._request(
            self._get_url,
            f"objects/folder_config/{folder}",
            data={
                "show_hosts": show_hosts,
            }
        )

    def get_all_folders(self, parent: str='/', recursive: bool=False, show_hosts: bool=False) -> APIResultType:
        """Gets a folder subtree

        Args:
            parent: Show all sub-folders of this folder. The default is the root-folder.
            recursive: List the folder (default: root) and all its sub-folders recursively.
            show_hosts: When True, all hosts that are stored in this folder will also be shown.

        Returns:
            (data, etag)
            data: list of folders
            etag: current etag value
        """
        parent = parent.replace('/', '~')
        return self._request(
            self._get_url,
            f"domain-types/folder_config/collections/all",
            data={
                "parent": parent,
                "recursive": recursive,
                "show_hosts": show_hosts,
            }
        )

    def delete_folder(self, folder: str) -> APIResultType:
        """Delete a folder

        Args:
            folder: Folder path

        Returns:
            ({}, '')
        """
        folder = folder.replace('/', '~')
        return self._request(
            self._delete_url,
            f"objects/folder_config/{folder}",
            ok_code=204,
        )

    def edit_folder(self, folder: str, etag: str|None=None, title: str|None=None, attributes={}, update_attr={}, remove_attr=[]) -> APIResultType:
        """Edit a folder

        Args:
            folder: The path of the folder being requested.
            etag: (optional) etag value, if not provided the folder will be looked up first using get_folder().
            title: (optional) The title of the folder. Used in the GUI.
            set_attr: Replace all currently set attributes on the folder with these attributes. Any previously set attributes which are not given here will be removed.
            update_attr: Just update the folder's attributes with these attributes. The previously set attributes will not be touched.
            unset_attr: A list of attributes which should be removed.

            Only pass one of set_attr, update_attr or unset_attr.

        Returns:
            (data, etag)
            data: folder's data
            etag: current etag value
        """
        folder = folder.replace('/', '~')
        if not etag:
            folderdata, etag = self.get_folder(folder)
        changes = {}
        if title:
            changes['title'] = title
        if attributes:
            changes['attributes'] = attributes
        elif update_attr:
            changes['update_attributes'] = update_attr
        elif remove_attr:
            changes['remove_attributes'] = remove_attr
        if changes:
            return self._request(
                self._put_url,
                f"objects/folder_config/{folder}",
                etag=etag,
                data=changes,
            )
        return None, ""

    def move_folder(self, folder: str, destination: str, etag: str="*") -> APIResultType:
        """Moves a folder into a destination folder.

        Args:
            folder: The path of the folder being requested.
            destination: Where the folder has to be moved to.
            etag: (optional) etag value, if not provided the folder will be looked up first using get_folder().

        Returns:
            (data, etag)
            data: folder's data
            etag: current etag value
        """
        folder = folder.replace('/', '~')
        destination = destination.replace('/', '~')
        return self._request(
            self._post_url,
            f"objects/folder_config/{folder}/actions/move/invoke",
            etag=etag,
            data={
                "destination": destination,
            },
        )

#   .--Host----------------------------------------------------------------.
#   |                         _   _           _                            |
#   |                        | | | | ___  ___| |_                          |
#   |                        | |_| |/ _ \/ __| __|                         |
#   |                        |  _  | (_) \__ \ |_                          |
#   |                        |_| |_|\___/|___/\__|                         |
#   |                                                                      |
#   +----------------------------------------------------------------------+
#   |                                                                      |
#   '----------------------------------------------------------------------'
#.

    def add_host(self, hostname: str, folder: str, attributes={}) -> APIResultType:
        """Adds a host to a folder in the CheckMK configuration.

        Args:
            hostname: unique name for the new host
            folder: The folder-id of the folder under which this folder shall be created. May be 'root' for the root-folder.

        Returns:
            (data, etag)
            data: host's data
            etag: current etag value
        """
        return self._request(
            self._post_url,
            f"domain-types/host_config/collections/all",
            data={
                'host_name': hostname,
                'folder': folder,
                'attributes': attributes,
            },
        )

    def get_host(self, hostname: str, effective_attr: bool=False) -> APIResultType:
        """Gets host configuration including eTag value.

        Args:
            hostname:  A hostname
            effective_attr: Show all effective attributes, which affect this host, not just the attributes which were set on this host specifically. This includes all attributes of all of this host's parent folders.

        Returns:
            (data, etag)
            data: host's data
            etag: current etag value
        """
        return self._request(
            self._get_url,
            f"objects/host_config/{hostname}",
            data={"effective_attributes": "true" if effective_attr else "false"}
        )

    def get_all_hosts(self, effective_attr: bool=False, attributes: bool=True) -> Tuple[ Mapping[str, Any], Mapping[str, Any] ]:
        """Gets all hosts from the CheckMK configuration.

        Args:
            effective_attr: Show all effective attributes, which affect this host, not just the attributes which were set on this host specifically. This includes all attributes of all of this host's parent folders.
            attributes: If False do not fetch hosts' data

        Returns:
            hosts: Dictionary of host data or dict of hostname -> URL depending on aatributes parameter
        """
        data, etag = self._request(
            self._get_url,
            f"domain-types/host_config/collections/all",
            data={"effective_attributes": "true" if effective_attr else "false"}
        )
        hosts = {}
        etags = {}
        for hinfo in data.get('value', []):
            if hinfo.get('domainType') == 'link':
                if attributes:
                    hostdata, etag = self._request(
                        self._get_url,
                        hinfo['href'],
                        data={"effective_attributes": "true" if effective_attr else "false"}
                    )
                    if hostdata.get('domainType') == 'host_config':
                        hosts[hostdata['id']] = hostdata['extensions']
                        etags[hostdata['id']] = etag
                else:
                    hosts[hinfo['title']] = hinfo['href']
            elif hinfo.get('domainType') == 'host_config':
                if attributes:
                    self_urls = [
                        link['href'] 
                        for link in hinfo.get("links", [])
                        if link["rel"] == "self"]
                    hostdata, etag, resp = self._get_absolute_url(
                        self_urls[0],
                        data={"effective_attributes": "true" if effective_attr else "false"}
                    )
                    if resp.status_code != 200:
                        resp.raise_for_status()
                    if hostdata.get('domainType') == 'host_config':
                        hosts[hostdata['id']] = hostdata['extensions']
                        etags[hostdata['id']] = etag
                else:
                    hosts[hinfo['title']] = hinfo['extensions']

        return hosts, etags

    def delete_host(self, hostname: str) -> APIResultType:
        """Deletes a host from the CheckMK configuration.

        Args:
            hostname: name of the host

        Returns:
            (data, etag)
            data: host's data
            etag: current etag value
        """
        return self._request(
            self._delete_url,
            f"objects/host_config/{hostname}",
            ok_code=204,
        )

    def edit_host(self, hostname: str, etag: str|None=None, set_attr={}, update_attr={}, unset_attr=[]) -> APIResultType:
        """Edit a host in the CheckMK configuration.

        Args:
            hostname: name of the host
            etag: (optional) etag value, if not provided the host will be looked up first using get_host().
            set_attr: Replace all currently set attributes on the host, with these attributes. Any previously set attributes which are not given here will be removed.
            update_attr: Just update the hosts attributes with these attributes. The previously set attributes will not be touched.
            unset_attr: A list of attributes which should be removed.

            Only pass one of set_attr, update_attr or unset_attr.

        Returns:
            (data, etag)
            data: host's data
            etag: current etag value
        """
        if not etag:
            hostdata, etag = self.get_host(hostname)
        changes = {}
        if set_attr:
            changes['attributes'] = set_attr
        elif update_attr:
            changes['update_attributes'] = update_attr
        elif unset_attr:
            changes['remove_attributes'] = unset_attr
        if changes:
            return self._request(
                self._put_url,
                f"objects/host_config/{hostname}",
                etag=etag,
                data=changes,
            )
        return None, ""

    def disc_host(self, hostname: str, mode: str="new") -> APIResultType:
        """Discovers services on a host.

        Args:
            hostname: name of the host

        Returns:
            (data, etag)
            data: discovery data
            etag: current etag value
        """
        return self._request(
            self._post_url,
            f"domain-types/service_discovery_run/actions/start/invoke",
            ok_code=[200, 204, 302],
            data={"host_name": hostname, "mode": mode},
        )

#   .--Activation----------------------------------------------------------.
#   |              _        _   _            _   _                         |
#   |             / \   ___| |_(_)_   ____ _| |_(_) ___  _ __              |
#   |            / _ \ / __| __| \ \ / / _` | __| |/ _ \| '_ \             |
#   |           / ___ \ (__| |_| |\ V / (_| | |_| | (_) | | | |            |
#   |          /_/   \_\___|\__|_| \_/ \__,_|\__|_|\___/|_| |_|            |
#   |                                                                      |
#   +----------------------------------------------------------------------+
#   |                                                                      |
#   '----------------------------------------------------------------------'
#.

    def _wait_for_activation(self, uri: str) -> RESTResultType:
        code = 302
        while code == 302:
            time.sleep(1)
            data, etag, resp = self._get_url(uri)
            code = resp.status_code
        return data, etag, resp

    def activate(self, sites: List[str]=[], force_foreign_changes: bool=False) -> APIResultType:
        """Activates pending changes

        Args:
            sites: On which sites the configuration shall be activated. An empty list means all sites which have pending changes.

        Returns:
            (data, etag): usually both empty
        """
        # sleep for 2s to let API settle down
        time.sleep(2)
        postdata = { 'redirect': False, 'sites': sites, 'force_foreign_changes': force_foreign_changes }
        data, etag, resp = self._post_url(
            "domain-types/activation_run/actions/activate-changes/invoke",
            etag='*',
            data=postdata,
        )
        if resp.status_code == 422:
            return data, etag
        if resp.status_code == 200:
            return data, etag
        if resp.status_code == 302:
            if data.get('domainType') == 'activation_run':
                for link in data.get('links', []):
                    if link.get('rel') == 'urn:com.checkmk:rels/wait-for-completion':
                        d, e, r = self._wait_for_activation(link.get('href'))
                        if r.status_code == 204:
                            return d, e
                        r.raise_for_status()
        resp.raise_for_status()
        return None, ""
    
    def pending_changes(self) -> APIResultType:
        data, etag, resp = self._get_url(
            "/domain-types/activation_run/collections/pending_changes"
        )
        if resp.status_code == 200:
            return data, etag
        resp.raise_for_status()
        return None, ""


#   .--Agent---------------------------------------------------------------.
#   |                        _                    _                        |
#   |                       / \   __ _  ___ _ __ | |_                      |
#   |                      / _ \ / _` |/ _ \ '_ \| __|                     |
#   |                     / ___ \ (_| |  __/ | | | |_                      |
#   |                    /_/   \_\__, |\___|_| |_|\__|                     |
#   |                            |___/                                     |
#   +----------------------------------------------------------------------+
#   |                                                                      |
#   '----------------------------------------------------------------------'
#.

    def bake_agents(self) -> APIResultType:
        """Bakes agent packages

        Returns:
            (data, etag): usually both empty
        """
        return self._request(
            self._post_url,
            "domain-types/agent/actions/bake/invoke",
        )

    def bake_sign_agents(self, key_id: int, passphrase: str) -> APIResultType:
        """Bakes and signs agent packages

        Returns:
            A tuple:
            - dict with keys 'links', 'resultType', and 'result' (which itself is a nested dict)
            - a string (job ID or transaction hash)
        """
        return self._request(
            self._post_url,
            "domain-types/agent/actions/bake_and_sign/invoke",
            data={
                "key_id": key_id,
                "passphrase": passphrase,
            }
        )

    def download_agent(self, hostname: str, ostype: str) -> Tuple[str, Any]:
        """Download agent package for a host

        Args:
            hostname: name of the host
            ostype: type of agent ("aix_tgz", "linux_deb", "linux_rpm", "linux_tgz", "solaris_pkg", "solaris_tgz" or "windows_msi")

        Returns:
            filename, filecontent
        """

        headers = self._session.headers.copy()
        headers["Accept"] = "application/octet-stream"

        resp = self._session.get(
            f"{self._api_url}/domain-types/agent/actions/download_by_host/invoke",
            params={
                "agent_type": "host_name",
                "host_name": hostname,
                "os_type": ostype,
            },
            headers=headers,
            stream=True,
        )
        if resp.status_code == 200:
            filename = resp.headers["content-disposition"].split("filename=")[1].strip('"')
            resp.raw.decode_content = True
            return filename, resp.raw
        resp.raise_for_status()
        return "", None

#   .--Downtime------------------------------------------------------------.
#   |           ____                      _   _                            |
#   |          |  _ \  _____      ___ __ | |_(_)_ __ ___   ___             |
#   |          | | | |/ _ \ \ /\ / / '_ \| __| | '_ ` _ \ / _ \            |
#   |          | |_| | (_) \ V  V /| | | | |_| | | | | | |  __/            |
#   |          |____/ \___/ \_/\_/ |_| |_|\__|_|_| |_| |_|\___|            |
#   |                                                                      |
#   +----------------------------------------------------------------------+
#   |                                                                      |
#   '----------------------------------------------------------------------'
#.

    def set_downtime(
            self,
            comment: str,
            start_time: str,
            end_time: str,
            hostname: str,
            services: List[str] | str | None = None
        ) -> APIResultType:
        """Sets a scheduled downtime on a host or a service

        Args:
            comment: string
            start_time: The start datetime of the new downtime. The format has to conform to the ISO 8601 profile 2017-07-21T17:32:28Z
            end_time: The end datetime of the new downtime. The format has to conform to the ISO 8601 profile 2017-07-21T17:42:28Z
            hostname: hostname
            services: if set a list of service descriptions

        Returns:
            (data, etag): usually empty
        """
        if services:
            if not isinstance(services, list):
                services = [ services ]
            return self._request(
                self._post_url,
                "domain-types/downtime/collections/service",
                ok_code=204,
                data={
                    'downtime_type': 'service',
                    'start_time':    start_time, # 2017-07-21T17:32:28Z
                    'end_time':      end_time,   # 2017-07-21T17:42:28Z
                    'comment':       comment,
                    'host_name':     hostname,
                    'service_descriptions': services,
                }
            )
        else:
            return self._request(
                self._post_url,
                "domain-types/downtime/collections/host",
                ok_code=204,
                data={
                    'downtime_type': 'host',
                    'start_time':    start_time, # 2017-07-21T17:32:28Z
                    'end_time':      end_time,   # 2017-07-21T17:42:28Z
                    'comment':       comment,
                    'host_name':     hostname,
                }
            )

    def revoke_downtime(self, hostname: str, services: List[str] | str | None = None) -> APIResultType:
        """Revokes scheduled downtime

        Args:
            hostname: name of host
            services: list of service descriptions. If empty, all scheduled downtimes for the host will be removed.

        Returns:
            (data, etag): usually empty
        """
        params: Mapping[str, Any] = {
            'delete_type': 'params',
            'host_name':    hostname,
        }
        if services:
            if not isinstance(services, list):
                services = [ services ]
            params['service_descriptions'] = services

        return self._request(
            self._post_url,
            "domain-types/downtime/actions/delete/invoke",
            ok_code=204,
            data=params,
        )

#   .--Acknowledge Problem-------------------------------------------------.
#   |       _        _                        _          _                 |
#   |      / \   ___| | ___ __   _____      _| | ___  __| | __ _  ___      |
#   |     / _ \ / __| |/ / '_ \ / _ \ \ /\ / / |/ _ \/ _` |/ _` |/ _ \     |
#   |    / ___ \ (__|   <| | | | (_) \ V  V /| |  __/ (_| | (_| |  __/     |
#   |   /_/   \_\___|_|\_\_| |_|\___/ \_/\_/ |_|\___|\__,_|\__, |\___|     |
#   |                                                      |___/           |
#   |               ____            _     _                                |
#   |              |  _ \ _ __ ___ | |__ | | ___ _ __ ___                  |
#   |              | |_) | '__/ _ \| '_ \| |/ _ \ '_ ` _ \                 |
#   |              |  __/| | | (_) | |_) | |  __/ | | | | |                |
#   |              |_|   |_|  \___/|_.__/|_|\___|_| |_| |_|                |
#   |                                                                      |
#   +----------------------------------------------------------------------+
#   |                                                                      |
#   '----------------------------------------------------------------------'
#.

    def acknowledge_host_problem(self, hostname: str, comment: str, sticky: bool=True, persistent: bool=False, notify: bool=False) -> APIResultType:
        """Acknowledges host problem

        Args:
            hostname: name of host
            comment: ack comment
            sticky, persistent, notify: options for ack

        Returns:
            (data, etag): usually empty
        """
        params={
            'acknowledge_type': 'host',
            'host_name': hostname,
            'comment': comment,
            'sticky': sticky,
            'persistent': persistent,
            'notify': notify,
        }
        return self._request(
            self._post_url,
            "/domain-types/acknowledge/collections/host",
            ok_code=204,
            data=params,
        )

    def acknowledge_service_problem(self, hostname: str, service: str, comment: str, sticky: bool=True, persistent: bool=False, notify: bool=False) -> APIResultType:
        """Acknowledges service problem

        Args:
            hostname: name of host
            service: service description
            comment: ack comment
            sticky, persistent, notify: options for ack

        Returns:
            (data, etag): usually empty
        """
        params={
            'acknowledge_type': 'service',
            'host_name': hostname,
            'service_description': service,
            'comment': comment,
            'sticky': sticky,
            'persistent': persistent,
            'notify': notify,
        }
        return self._request(
            self._post_url,
            "/domain-types/acknowledge/collections/service",
            ok_code=204,
            data=params,
        )

#   .--User----------------------------------------------------------------.
#   |                         _   _                                        |
#   |                        | | | |___  ___ _ __                          |
#   |                        | | | / __|/ _ \ '__|                         |
#   |                        | |_| \__ \  __/ |                            |
#   |                         \___/|___/\___|_|                            |
#   |                                                                      |
#   +----------------------------------------------------------------------+
#   |                                                                      |
#   '----------------------------------------------------------------------'
#.

    def create_user(self, username: str, fullname: str, args: Mapping[str, str]) -> APIResultType:
        """Creates a new user

        Args:
            username: A unique username for the user
            fullname: The alias or full name of the user
            args: additional options (see REST API documentation)

        Returns:
            (data, etag): new user object and eTag
        """
        params={
            'username': username,
            'fullname': fullname,
        }
        params.update(args)
        return self._request(
            self._post_url,
            "domain-types/user_config/collections/all",
            data=params,
        )

    def get_user(self, username: str) -> APIResultType:
        """Show a user

        Args:
            username: Username

        Returns:
            (data, etag): user object and eTag
        """
        return self._request(
            self._get_url,
            f"objects/user_config/{username}",
        )

    def edit_user(self, username: str, etag: str|None=None, args: Mapping[str, str]|None=None) -> APIResultType:
        """Edit a user

        Args:
            username: The name of the user to edit
            etag: The value of the, to be modified, object's ETag header.
            args: additional options (see REST API documentation)

        Returns:
            (data, etag): the user object and eTag
        """
        if not etag:
            _, etag = self.get_user(username)
        return self._request(
            self._put_url,
            f"objects/host_config/{username}",
            etag=etag,
            data=args
        )

    def delete_user(self, username: str) -> APIResultType:
        """Delete a user

        Args:
            username: The name of the user to delete

        Returns:
            Nothing
        """
        return self._request(
            self._delete_url,
            f"objects/user_config/{username}",
            ok_code=204,
        )

#   .--Role----------------------------------------------------------------.
#   |                          ____       _                                |
#   |                         |  _ \ ___ | | ___                           |
#   |                         | |_) / _ \| |/ _ \                          |
#   |                         |  _ < (_) | |  __/                          |
#   |                         |_| \_\___/|_|\___|                          |
#   |                                                                      |
#   +----------------------------------------------------------------------+
#   |                                                                      |
#   '----------------------------------------------------------------------'
#.

    def create_role(self, role_id: str, new_role_id: str, new_alias: str) -> APIResultType:
        params = {
            "role_id": role_id,
            "new_role_id": new_role_id,
            "new_alias": new_alias,
        }
        return self._request(
            self._post_url,
            "domain-types/user_role/collections/all",
            data=params,
        )
        
    def get_all_roles(self) -> APIResultType:
        return self._request(
            self._get_url,
            "domain-types/user_role/collections/all",
        )
    
    def delete_role(self, role_id: str) -> APIResultType:
        return self._request(
            self._delete_url,
            f"objects/user_role/{role_id}",
            ok_code=204,
        )
    
    def edit_role(
            self,
            role_id: str,
            new_role_id: str|None=None,
            new_alias: str|None=None,
            new_basedon: str|None=None,
            new_permissions: Mapping[str, str]={},
        ) -> APIResultType:
        params={}
        if new_role_id:
            params["new_role_id"] = new_role_id
        if new_alias:
            params["new_alias"] = new_alias
        if new_basedon:
            params["new_basedon"] = new_basedon
        if new_permissions:
            params["new_permissions"] = new_permissions
        if params:
            return self._request(
                self._put_url,
                f"objects/user_role/{role_id}",
                etag=None,
                data=params,
            )
        return None, ""

    def get_role(self, role_id: str) -> APIResultType:
        return self._request(
            self._get_url,
            f"objects/user_role/{role_id}",
        )

#   .--Contact Group-------------------------------------------------------.
#   |   ____            _             _      ____                          |
#   |  / ___|___  _ __ | |_ __ _  ___| |_   / ___|_ __ ___  _   _ _ __     |
#   | | |   / _ \| '_ \| __/ _` |/ __| __| | |  _| '__/ _ \| | | | '_ \    |
#   | | |__| (_) | | | | || (_| | (__| |_  | |_| | | | (_) | |_| | |_) |   |
#   |  \____\___/|_| |_|\__\__,_|\___|\__|  \____|_|  \___/ \__,_| .__/    |
#   |                                                            |_|       |
#   +----------------------------------------------------------------------+
#   |                                                                      |
#   '----------------------------------------------------------------------'
#.

    def create_contactgroup(self, name: str, alias: str) -> APIResultType:
        """Create a contact group

        Args:
            name: A unique name for the contact group.
            alias: An alias for the contact group.

        Returns:
            (data, etag): contact group object and eTag    
        """
        return self._request(
            self._post_url,
            "domain-types/contact_group_config/collections/all",
            data={
                "name": name,
                "alias": alias,
            },
        )

    def get_contactgroup(self, name: str) -> APIResultType:
        """Get a contact group

        Args:
            name: The name of the contact group.

        Returns:
            (data, etag): contact group object and eTag    
        """
        return self._request(
            self._get_url,
            f"objects/contact_group_config/{name}"
        )

    def get_all_contactgroups(self) -> APIResultType:
        """Get all contact groups

        Returns:
            (data, etag): contact group objects and eTag    
        """
        return self._request(
            self._get_url,
            f"domain-types/contact_group_config/collections/all"
        )

    def edit_contactgroup(self, name: str, alias: str, etag: str="*") -> APIResultType:
        """Change the contact group's alias

        Args:
            name: The name of the contact group.
            alias: The new alias.
            etag: The value of the, to be modified, object's ETag header.

        Returns:
            (data, etag): contact group object and eTag    
        """
        return self._request(
            self._put_url,
            f"objects/contact_group_config/{name}",
            etag=etag,
            data={
                "alias": alias,
            }
        )

    def delete_contactgroup(self, name: str) -> APIResultType:
        """Delete the contact group

        Args:
            name: The name of the contact group.
        """
        return self._request(
            self._delete_url,
            f"objects/contact_group_config/{name}",
            ok_code=204,
        )

#   .--Timeperiod----------------------------------------------------------.
#   |        _____ _                                _           _          |
#   |       |_   _(_)_ __ ___   ___ _ __   ___ _ __(_) ___   __| |         |
#   |         | | | | '_ ` _ \ / _ \ '_ \ / _ \ '__| |/ _ \ / _` |         |
#   |         | | | | | | | | |  __/ |_) |  __/ |  | | (_) | (_| |         |
#   |         |_| |_|_| |_| |_|\___| .__/ \___|_|  |_|\___/ \__,_|         |
#   |                              |_|                                     |
#   +----------------------------------------------------------------------+
#   |                                                                      |
#   '----------------------------------------------------------------------'
#.

    def create_timeperiod(
            self,
            name: str,
            alias: str,
            active_time_ranges: List[Mapping[str, str | List[Mapping[str, str]]]],
            exceptions: List[Mapping[str, str | List[Mapping[str, str]]]]= [],
            exclude: List[str] = []
        ) -> APIResultType:
        """Create a time period

        Args:
            name: A unique name for the time period.
            alias: An alias for the time period.
            active_time_ranges: The list of active time ranges.
            exceptions: A list of additional time ranges to be added.
            exclude: A list of time period aliases whose periods are excluded.

        Returns:
            Nothing
        """
        params={
            'name': name,
            'alias': alias,
            'active_time_ranges': active_time_ranges,
        }
        if exceptions:
            params['exceptions'] = exceptions
        if exclude:
            params['exclude'] = exclude
        return self._request(
            self._post_url,
            "domain-types/time_period/collections/all",
            data=params,
        )

    def get_timeperiods(self) -> APIResultType:
        """Show all time periods

        Args:
            None

        Returns:
            list of timeperiods
            etag
        """
        return self._request(
            self._get_url,
            "domain-types/time_period/collections/all",
        )

    def delete_timeperiod(self, name: str, etag: str) -> APIResultType:
        """Delete a time period

        Args:
            name: name of the time period
            etag: The value of the, to be modified, object's ETag header.

        Returns:
            Nothing
        """
        return self._request(
            self._delete_url,
            f"objects/time_period/{name}",
            ok_code=204,
            etag=etag,
        )

    def get_timeperiod(self, name: str) -> APIResultType:
        """Show a time period

        Args:
            name: name of the time period

        Returns:
            timeperiod
            etag
        """
        return self._request(
            self._get_url,
            f"objects/time_period/{name}",
        )

    def edit_timeperiod(
            self,
            name: str,
            etag: str,
            alias: str|None=None,
            active_time_ranges: List[Mapping[str, str | List[Mapping[str, str]]]] = [],
            exceptions: List[Mapping[str, str | List[Mapping[str, str]]]] = [],
            exclude: List[str] = [],
        ) -> APIResultType:
        """Update a time period

        Args:
            name: name of the time period
            etag: The value of the, to be modified, object's ETag header.
            active_time_ranges: The list of active time ranges.
            exceptions: A list of additional time ranges to be added.
            exclude: A list of time period aliases whose periods are excluded.

        Returns:
            edited timeperiod
        """
        params={}
        if alias:
            params['alias'] = alias
        if active_time_ranges:
            params['active_time_ranges'] = active_time_ranges
        if exceptions:
            params['exceptions'] = exceptions
        if exclude:
            params['exclude'] = exclude
        if params:
            return self._request(
                self._put_url,
                f"objects/time_period/{name}",
                etag=etag,
                data=params,
            )
        return None, ""

#   .--Ruleset-------------------------------------------------------------.
#   |                  ____        _                _                      |
#   |                 |  _ \ _   _| | ___  ___  ___| |_                    |
#   |                 | |_) | | | | |/ _ \/ __|/ _ \ __|                   |
#   |                 |  _ <| |_| | |  __/\__ \  __/ |_                    |
#   |                 |_| \_\\__,_|_|\___||___/\___|\__|                   |
#   |                                                                      |
#   +----------------------------------------------------------------------+
#   |                                                                      |
#   '----------------------------------------------------------------------'
#.

    def get_rulesets(self) -> APIResultType:
        """Show all rulesets

        Args:
            None

        Returns:
            list of rulesets
            etag
        """
        return self._request(
            self._get_url,
            "domain-types/ruleset/collections/all",
        )

    def search_rulesets(
            self,
            fulltext: str|None=None,
            folder: str|None=None,
            deprecated: bool=False,
            used: bool=True,
            name: str|None=None,
        ) -> APIResultType:
        params: Mapping[str, Any] = {
            'deprecated': deprecated,
            'used': used,
        }
        if fulltext:
            params['fulltext'] = fulltext
        if folder:
            params['folder'] = folder
        if name:
            params['name'] = name
        return self._request(
            self._get_url,
            'domain-types/ruleset/collections/all',
            data = params,
        )

#   .--Rule----------------------------------------------------------------.
#   |                         ____        _                                |
#   |                        |  _ \ _   _| | ___                           |
#   |                        | |_) | | | | |/ _ \                          |
#   |                        |  _ <| |_| | |  __/                          |
#   |                        |_| \_\\__,_|_|\___|                          |
#   |                                                                      |
#   +----------------------------------------------------------------------+
#   |                                                                      |
#   '----------------------------------------------------------------------'
#.

    def create_rule(self, ruleset_name: str, folder: str, value_raw: str, conditions={}, properties={}) -> APIResultType:
        """Creates a rule

        Args:
            ruleset_name
            folder
            conditions
            properties
            value_raw

        Returns:
            rule
            etag
        """
        return self._request(
            self._post_url,
            "domain-types/rule/collections/all",
            data={
                'ruleset': ruleset_name,
                'properties': properties,
                'value_raw': value_raw,
                'folder': folder,
                'conditions': conditions,
            },
        )
        
        
    def get_rules(self, ruleset_name: str) -> APIResultType:
        """Gets rules from ruleset by name

        Args:
            ruleset_name

        Returns:
            rules
            etag
        """
        return self._request(
            self._get_url,
            "domain-types/rule/collections/all",
            data={'ruleset_name': ruleset_name},
        )

    def delete_rule(self, rule_id: str) -> APIResultType:
        """Delete a rule

        Args:
            rule_id: The ID of the rule.
        """
        return self._request(
            self._delete_url,
            f"/objects/rule/{rule_id}",
        )

    def edit_rule(self, rule_id: str, etag: str, value_raw: str, conditions={}, properties={}) -> APIResultType:
        return self._request(
            self._put_url,
            f'objects/rule/{rule_id}',
            etag=etag,
            data={
                'properties': properties,
                'value_raw': value_raw,
                'conditions': conditions,
            }
        )
    
    def move_rule(self, rule_id: str, etag: str, position: str, folder: str|None=None, neighbor_id: str|None=None) -> APIResultType:
        params: Mapping[str, Any] = {
            'position': position,
        }
        if position in ['top_of_folder', 'bottom_of_folder']:
            params['folder'] = folder
        if position in ['after_specific_rule', 'before_specific_rule']:
            params['rule_id'] = neighbor_id
        return self._request(
            self._post_url,
            f'objects/rule/{rule_id}/actions/move/invoke',
            etag=etag,
            data=params,
        )

#   .--Host Tag Groups-----------------------------------------------------.
#   |                _   _           _     _____                           |
#   |               | | | | ___  ___| |_  |_   _|_ _  __ _                 |
#   |               | |_| |/ _ \/ __| __|   | |/ _` |/ _` |                |
#   |               |  _  | (_) \__ \ |_    | | (_| | (_| |                |
#   |               |_| |_|\___/|___/\__|   |_|\__,_|\__, |                |
#   |                                                |___/                 |
#   |                    ____                                              |
#   |                   / ___|_ __ ___  _   _ _ __  ___                    |
#   |                  | |  _| '__/ _ \| | | | '_ \/ __|                   |
#   |                  | |_| | | | (_) | |_| | |_) \__ \                   |
#   |                   \____|_|  \___/ \__,_| .__/|___/                   |
#   |                                        |_|                           |
#   +----------------------------------------------------------------------+
#   |                                                                      |
#   '----------------------------------------------------------------------'
#.

    def create_host_tag_group(self, name: str, title: str, tags: List[Mapping[str, str]], topic: str|None = None, help: str|None = None) -> APIResultType:
        """Create a host tag group

        Args:
            name: A unique name for the host tag group.
            title: An alias for the host tag group.
            tags: A list of host tags belonging to the host tag group (list of dict)
            topic: Different tags can be grouped in a topic (string)
            help: A help description for the tag group (string)

        Returns:
            (taggroup, etag)
        """
        params={
            'id': name,
            'title': title,
            'tags': tags,
        }
        if topic:
            params['topic'] = topic
        if help:
            params['help'] = help
        return self._request(
            self._post_url,
            "domain-types/host_tag_group/collections/all",
            data=params,
        )

    def get_host_tag_groups(self) -> APIResultType:
        """Show all host tag groups

        Args:
            None

        Returns:
            list of host tag groups
            etag
        """
        return self._request(
            self._get_url,
            "domain-types/host_tag_group/collections/all",
        )

    def get_host_tag_group(self, name: str) -> APIResultType:
        """Show a host tag group

        Args:
            name: name of the host tag group

        Returns:
            host tag group
            etag
        """
        return self._request(
            self._get_url,
            f"objects/host_tag_group/{name}",
        )

    def delete_host_tag_group(self, name: str) -> APIResultType:
        """Delete a host tag group

        Args:
            name: name of the host tag group

        Returns:
            Nothing
        """
        return self._request(
            self._delete_url,
            f"objects/host_tag_group/{name}",
            ok_code=204,
        )

    def edit_host_tag_group(
            self,
            name: str,
            etag: str,
            title: str|None = None,
            topic: str|None = None,
            help: str|None = None,
            tags: List[Mapping[str, str]] = [],
            repair: bool = False
        ) -> APIResultType:
        """Update a host tag group

        Args:
            name: name of the host tag group
            etag: The value of the, to be modified, object's ETag header.
            title: A title for the host tag
            topic: Different tags can be grouped in a topic
            help: A help description for the tag group
            tags: A list of host tags belonging to the host tag group

        Returns:
            host tag group
            etag
        """
        params: Mapping[str, Any] = {'repair': repair}
        if title:
            params['title'] = title
        if topic:
            params['topic'] = topic
        if help:
            params['help'] = help
        if len(tags) > 0:
            params['tags'] = tags
        if params:
            return self._request(
                self._put_url,
                f"objects/host_tag_group/{name}",
                etag=etag,
                data=params,
            )
        return None, ""

#   .--Auxiliary Tags------------------------------------------------------.
#   |      _              _ _ _                    _____                   |
#   |     / \  _   ___  _(_) (_) __ _ _ __ _   _  |_   _|_ _  __ _ ___     |
#   |    / _ \| | | \ \/ / | | |/ _` | '__| | | |   | |/ _` |/ _` / __|    |
#   |   / ___ \ |_| |>  <| | | | (_| | |  | |_| |   | | (_| | (_| \__ \    |
#   |  /_/   \_\__,_/_/\_\_|_|_|\__,_|_|   \__, |   |_|\__,_|\__, |___/    |
#   |                                      |___/             |___/         |
#   +----------------------------------------------------------------------+
#   |                                                                      |
#   '----------------------------------------------------------------------'
#.

    def create_aux_tag(self, name: str, title: str, topic: str, help: str|None = None) -> APIResultType:
        """Create an auxiliary tag

        Args:
            name: A unique name for the auxliary tag.
            title: An alias for the auxiliary tag.
            topic: Different tags can be grouped in a topic (string)
            help: A help description for the auxiliary tag (string)

        Returns:
            (auxtag, etag)
        """
        params={
            'aux_tag_id': name,
            'title': title,
            'topic': topic,
        }
        if help:
            params['help'] = help
        return self._request(
            self._post_url,
            "domain-types/aux_tag/collections/all",
            data=params,
        )

    def get_aux_tags(self) -> APIResultType:
        """Show all auxiliary tags

        Args:
            None

        Returns:
            list of auxiliary tags
            etag
        """
        return self._request(
            self._get_url,
            "domain-types/aux_tag/collections/all",
        )

    def get_aux_tag(self, name: str) -> APIResultType:
        """Show an auxiliary tag

        Args:
            name: name of the auxiliary tag

        Returns:
            auxiliary tag
            etag
        """
        return self._request(
            self._get_url,
            f"objects/aux_tag/{name}",
        )

    def delete_aux_tag(self, name: str) -> APIResultType:
        """Delete an auxiliary tag

        Args:
            name: name of the auxiliary tag

        Returns:
            Nothing
        """
        return self._request(
            self._post_url,
            f"objects/aux_tag/{name}/actions/delete/invoke",
            ok_code=204,
        )

    def edit_aux_tag(self, name: str, title: str|None = None, topic: str|None = None, help: str|None = None) -> APIResultType:
        """Update an auxiliary tag

        Args:
            name: name of the auxiliary tag
            title: A title for the host tag
            topic: Different tags can be grouped in a topic
            help: A help description for the tag group

        Returns:
            auxiliary tag
            etag
        """
        params = {}
        if title:
            params['title'] = title
        if topic:
            params['topic'] = topic
        if help:
            params['help'] = help
        if params:
            return self._request(
                self._put_url,
                f"objects/aux_tag/{name}",
                etag='*',
                data=params,
            )
        return None, ""

#   .--Notifications-------------------------------------------------------.
#   |       _   _       _   _  __ _           _   _                        |
#   |      | \ | | ___ | |_(_)/ _(_) ___ __ _| |_(_) ___  _ __  ___        |
#   |      |  \| |/ _ \| __| | |_| |/ __/ _` | __| |/ _ \| '_ \/ __|       |
#   |      | |\  | (_) | |_| |  _| | (_| (_| | |_| | (_) | | | \__ \       |
#   |      |_| \_|\___/ \__|_|_| |_|\___\__,_|\__|_|\___/|_| |_|___/       |
#   |                                                                      |
#   +----------------------------------------------------------------------+
#   |                                                                      |
#   '----------------------------------------------------------------------'
#.

    def create_notification_rule(self, rule_config: Mapping[str, Any]) -> APIResultType:
        """Create a notification rule

        Args:
            rule_config: the configuration of the rule as described in the API documentation

        Returns:
            (rule, etag)
        """
        return self._request(
            self._post_url,
            "domain-types/notification_rule/collections/all",
            data={
                "rule_config": rule_config,
            },
        )

    def get_all_notification_rules(self) -> APIResultType:
        """Show all notification rules

        Args:
            None

        Returns:
            list of notification rules
            etag
        """
        return self._request(
            self._get_url,
            "domain-types/notification_rule/collections/all",
        )

    def get_notification_rule(self, rule_id: str) -> APIResultType:
        """Show a notification rule

        Args:
            rule_id: UUID of the notification rule

        Returns:
            notification rule
            etag
        """
        return self._request(
            self._get_url,
            f"objects/notification_rule/{rule_id}",
        )

    def delete_notification_rule(self, rule_id: str) -> APIResultType:
        """Delete a notification rule

        Args:
            rule_id: UUID of the notification rule

        Returns:
            Nothing
        """
        return self._request(
            self._post_url,
            f"objects/notification_rule/{rule_id}/actions/delete/invoke",
            ok_code=204,
        )

    def edit_notification_rule(self, rule_id: str, rule_config: Mapping[str, Any]) -> APIResultType:
        """Replace a notification rule

        Args:
            rule_id: UUID of the notification rule
            rule_config: the configuration of the rule as described in the API documentation

        Returns:
            notification rule
            etag
        """
        return self._request(
            self._put_url,
            f"objects/notification_rule/{rule_id}",
            data={
                "rule_config": rule_config,
            },
        )

#   .--Host Groups---------------------------------------------------------.
#   |        _   _           _      ____                                   |
#   |       | | | | ___  ___| |_   / ___|_ __ ___  _   _ _ __  ___         |
#   |       | |_| |/ _ \/ __| __| | |  _| '__/ _ \| | | | '_ \/ __|        |
#   |       |  _  | (_) \__ \ |_  | |_| | | | (_) | |_| | |_) \__ \        |
#   |       |_| |_|\___/|___/\__|  \____|_|  \___/ \__,_| .__/|___/        |
#   |                                                   |_|                |
#   +----------------------------------------------------------------------+
#   |                                                                      |
#   '----------------------------------------------------------------------'
#.

    def bulk_create_host_groups(self, entries: Mapping[str, str] = {}) -> APIResultType:
        """Bulk create host groups

        Args:
           entries: Mapping of host group name to alias (title)

        Returns:
          (list of host groups, etag)
        """
        list_of_host_groups = []
        for name, title in entries.items():
            list_of_host_groups.append({'name': name, 'alias': title})
        return self._request(
            self._post_url,
            "domain-types/host_group_config/actions/bulk-create/invoke",
            data={
                "entries": list_of_host_groups,
            })
        

    def bulk_delete_host_groups(self, entries: List[str]= []) -> APIResultType:
        """Bulk delete host groups

        Args:
           entries: list of host group names

        Returns:
          None
        """
        return self._request(
            self._post_url,
            "domain-types/host_group_config/actions/bulk-delete/invoke",
            ok_code=204,
            data={
                "entries": entries,
            })

    def bulk_edit_host_groups(self, entries: Mapping[str, str] = {}) -> APIResultType:
        """Bulk update host groups (change alias)

        Args:
           entries: Mapping of host group name to alias (title)

        Returns:
          (list of host groups, etag)
        """
        list_of_host_groups = []
        for name, title in entries.items():
            list_of_host_groups.append({'name': name, 'attributes': {'alias': title}})
        return self._request(
            self._put_url,
            "domain-types/host_group_config/actions/bulk-update/invoke",
            etag='*',
            data={
                "entries": list_of_host_groups,
            })

    def create_host_group(self, name: str, title: str) -> APIResultType:
        """Create host group

        Args:
            name: internal name of host group
            title: human readable alias of host group

        Returns:
            (host group, etag)
        """
        return self._request(
            self._post_url,
            "domain-types/host_group_config/collections/all",
            data={
                "name": name,
                "alias": title,
            })

    def get_all_host_groups(self) -> APIResultType:
        """Show all host groups

        Args:
            None

        Returns:
            list of host groups
            etag
        """
        return self._request(
            self._get_url,
            "domain-types/host_group_config/collections/all",
        )

    def delete_host_group(self, name: str) -> APIResultType:
        """Delete a host group

        Args:
            name: internal name of host group

        Returns:
            None
        """
        return self._request(
            self._delete_url,
            f"objects/host_group_config/{name}",
            ok_code=204,
        )
        
    def get_host_group(self, name: str) -> APIResultType:
        """Show a host group

        Args:
            name: internal name of host group

        Returns:
            (host group, etag)
        """
        return self._request(
            self._get_url,
            f"objects/host_group_config/{name}"
        )

    def edit_host_group(self, name: str, title: str, etag: str="*") -> APIResultType:
        """Update a host group

        Args:
            name: internal name of host group
            title: human readable alias of host group

        Returns:
            (host group, etag)
        """
        return self._request(
            self._put_url,
            f"objects/host_group_config/{name}",
            etag=etag,
            data={
                "alias": title,
            })

#   .--Host Status---------------------------------------------------------.
#   |         _   _           _     ____  _        _                       |
#   |        | | | | ___  ___| |_  / ___|| |_ __ _| |_ _   _ ___           |
#   |        | |_| |/ _ \/ __| __| \___ \| __/ _` | __| | | / __|          |
#   |        |  _  | (_) \__ \ |_   ___) | || (_| | |_| |_| \__ \          |
#   |        |_| |_|\___/|___/\__| |____/ \__\__,_|\__|\__,_|___/          |
#   |                                                                      |
#   +----------------------------------------------------------------------+
#   |                                                                      |
#   '----------------------------------------------------------------------'
#.

    def get_host_status(self, sites: List[str]=[], query: Mapping[str, Any]={}, columns: List[str]=[]) -> APIResultType:
        """Get host status

        Args:
            sites: Restrict the query to this particular site.
            query: An query expression of the Livestatus 'hosts' table in nested dictionary form.
            columns: The desired columns of the hosts table. If left empty, a default set of columns is used.

        Returns:
            (list of dicts in "value", etag)
        """
        data: Mapping[str, Any] = {}
        if sites:
            data["sites"] = sites
        if query:
            data["query"] = query
        if columns:
            data["columns"] = columns
        return self._request(
            self._post_url,
            "/domain-types/host/collections/all",
            data = data,
        )
            
#   .--Service Status------------------------------------------------------.
#   |   ____                  _            ____  _        _                |
#   |  / ___|  ___ _ ____   _(_) ___ ___  / ___|| |_ __ _| |_ _   _ ___    |
#   |  \___ \ / _ \ '__\ \ / / |/ __/ _ \ \___ \| __/ _` | __| | | / __|   |
#   |   ___) |  __/ |   \ V /| | (_|  __/  ___) | || (_| | |_| |_| \__ \   |
#   |  |____/ \___|_|    \_/ |_|\___\___| |____/ \__\__,_|\__|\__,_|___/   |
#   |                                                                      |
#   +----------------------------------------------------------------------+
#   |                                                                      |
#   '----------------------------------------------------------------------'
#.

    def get_service_status(self, sites: List[str]=[], query: Mapping[str, Any]={}, columns: List[str]=[], host_name: str="") -> APIResultType:
        """Get service status

        Args:
            sites: Restrict the query to this particular site.
            query: An query expression of the Livestatus 'services' table in nested dictionary form.
            columns: The desired columns of the services table. If left empty, a default set of columns is used.
            host_name: A hostname.

        Returns:
            (list of dicts in "value", etag)
        """
        
        data = {}
        if sites:
            data["sites"] = sites
        if query:
            data["query"] = query
        if columns:
            data["columns"] = columns
        if host_name:
            data["host_name"] = host_name
        return self._request(
            self._post_url,
            "/domain-types/service/collections/all",
            data = data,
        )
        
#   .--Site Management-----------------------------------------------------.
#   |                           ____  _ _                                  |
#   |                          / ___|(_) |_ ___                            |
#   |                          \___ \| | __/ _ \                           |
#   |                           ___) | | ||  __/                           |
#   |                          |____/|_|\__\___|                           |
#   |                                                                      |
#   |    __  __                                                   _        |
#   |   |  \/  | __ _ _ __   __ _  __ _  ___ _ __ ___   ___ _ __ | |_      |
#   |   | |\/| |/ _` | '_ \ / _` |/ _` |/ _ \ '_ ` _ \ / _ \ '_ \| __|     |
#   |   | |  | | (_| | | | | (_| | (_| |  __/ | | | | |  __/ | | | |_      |
#   |   |_|  |_|\__,_|_| |_|\__,_|\__, |\___|_| |_| |_|\___|_| |_|\__|     |
#   |                             |___/                                    |
#   +----------------------------------------------------------------------+
#   |                                                                      |
#   '----------------------------------------------------------------------'
#.

    def delete_site_connection(self, site_id: str) -> APIResultType:
        """Delete a site connection

        Args:
            site_id: The site ID

        Returns:
            Nothing
        """
        return self._request(
            self._delete_url,
            f'objects/site_connection/{site_id}/actions/delete/invoke',
            ok_code=204,
        )

    def create_site_connection(self, site_config: Mapping[str, Any]) -> APIResultType:
        """Create a site connection

        Args:
            site_config: Dictionary with the site's configuration

        Returns:
            (site, etag)
        """
        return self._request(
            self._post_url,
            'domain-types/site_connection/collections/all',
            data=site_config,
        )

    def get_all_site_connections(self) -> APIResultType:
        """Returns all sites"""
        return self._request(
            self._get_url,
            'domain-types/site_connection/collections/all',
        )

    def edit_site_connection(self, site_id: str, site_config: Mapping[str, Any]) -> APIResultType:
        return self._request(
            self._put_url,
            f'objects/site_connection/{site_id}',
            data=site_config,
        )

    def get_site_connection(self, site_id: str) -> APIResultType:
        return self._request(
            self._get_url,
            f'objects/site_connection/{site_id}',
        )

    def login_site(self, site_id: str, username: str, password: str) -> APIResultType:
        params = {
            'username': username,
            'password': password,
        }
        return self._request(
            self._post_url,
            f'objects/site_connection/{site_id}/actions/login/invoke',
            data=params,
            ok_code=204,
        )

    def logout_site(self, site_id: str) -> APIResultType:
        return self._request(
            self._post_url,
            f'objects/site_connection/{site_id}/actions/logout/invoke',
            ok_code=204,
        )

    def version(self) -> APIResultType:
        return self._request(
            self._get_url,
            "version",
        )

#   .--Passwords-----------------------------------------------------------.
#   |           ____                                     _                 |
#   |          |  _ \ __ _ ___ _____      _____  _ __ __| |___             |
#   |          | |_) / _` / __/ __\ \ /\ / / _ \| '__/ _` / __|            |
#   |          |  __/ (_| \__ \__ \\ V  V / (_) | | | (_| \__ \            |
#   |          |_|   \__,_|___/___/ \_/\_/ \___/|_|  \__,_|___/            |
#   |                                                                      |
#   +----------------------------------------------------------------------+
#   |                                                                      |
#   '----------------------------------------------------------------------'
#.

    def create_password(
            self,
            name: str, 
            title: str,
            password: str,
            comment: str="",
            documentation_url: str="",
            editable_by: str="",
            shared: List[str]=[]
        ) -> APIResultType:
        params: Mapping[str, Any] = {
            "ident": name,
            "title": title,
            "password": password,
        }
        if comment:
            params['comment'] = comment
        if documentation_url:
            params['documentation_url'] = documentation_url
        if editable_by:
            params['editable_by'] = editable_by
        if shared:
            params['shared'] = shared
        return self._request(
            self._post_url,
            'domain-types/password/collections/all',
            data=params,
        )
    
    def get_all_passwords(self) -> APIResultType:
        return self._request(
            self._get_url,
            'domain-types/password/collections/all',
        )

    def delete_password(self, name: str) -> APIResultType:
        return self._request(
            self._delete_url,
            f'objects/password/{name}',
            ok_code=204,
        )

    def get_password(self, name: str) -> APIResultType:
        return self._request(
            self._get_url,
            f'objects/password/{name}',
        )

    def edit_password(
            self,
            name: str,
            etag: str,
            title: str="",
            comment: str="",
            documentation_url: str="",
            password: str="",
            editable_by: str="",
            shared: List[str]=[],
        ) -> APIResultType:
        params = {}
        if title:
            params['title'] = title
        if comment:
            params['comment'] = comment
        if documentation_url:
            params['documentation_url'] = documentation_url
        if password:
            params['password'] = password
        if editable_by:
            params['editable_by'] = editable_by
        if shared:
            params['shared'] = shared
        if params:
            return self._request(
                self._put_url,
                f'objects/password/{name}',
                etag=etag,
                data=params,
            )
        return None, ""

#
#   .--MULTISITE-----------------------------------------------------------.
#   |           __  __ _   _ _   _____ ___ ____ ___ _____ _____            |
#   |          |  \/  | | | | | |_   _|_ _/ ___|_ _|_   _| ____|           |
#   |          | |\/| | | | | |   | |  | |\___ \| |  | | |  _|             |
#   |          | |  | | |_| | |___| |  | | ___) | |  | | | |___            |
#   |          |_|  |_|\___/|_____|_| |___|____/___| |_| |_____|           |
#   |                                                                      |
#   +----------------------------------------------------------------------+
#   |                                                                      |
#   '----------------------------------------------------------------------'
#.
    
class MultisiteAPI():
    def __init__(self, site_url: str|None=None, api_user: str|None=None, api_secret: str|None=None):
        if not site_url:
            site_url = _site_url()
        if not site_url:
            raise RuntimeError("site_url is not specified")
        if not api_secret:
            api_user, api_secret = _site_creds(api_user)
        self._site_url = _check_mk_url(site_url)

        if not api_user and not api_secret:
            raise RuntimeError("No api_user and api_secret")

        self._session = requests.session()
        self._session.auth = HTTPBasicAuth(username=str(api_user), password=str(api_secret))
        self._session.headers['User-Agent'] = f'check_mk_api/{__version__}'

        self._base_params = {
            'request_format': 'python',
            'output_format': 'python',
            '_transid': '-1',
        }

    def _api_request(self, api_url: str, params, data=None) -> Tuple[Any, Any]:
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            params.update(self._base_params)
            if data:
                resp = self._session.post(
                    self._site_url + api_url,
                    params=params,
                    data='request=%s' % repr(data),
                    allow_redirects=False,
                )
            else:
                resp = self._session.get(
                    self._site_url + api_url,
                    params=params,
                    allow_redirects=False,
                )
            if resp.status_code == 200:
                if "MESSAGE: " in resp.text:
                    msg = resp.text[resp.text.find("\n")+1:]
                    return literal_eval(msg)
                if resp.text.startswith('ERROR: '):
                    raise ValueError(resp.text[7:])
                return literal_eval(resp.text)
            if resp.status_code == 302:
                raise ValueError(f"Got redirection, maybe wrong credentials")
            resp.raise_for_status()
        return None, ""

    def view(self, view_name: str, **kwargs) -> List[Mapping[str, str]]:
        """Fetches data from a Multisite view

        Args:
            view_name: name of the view to query
            kwargs: more arguments for the view

        Returns:
            List of Dictionaries, every item is a Dict(TableHeader -> Value) for the row
        """
        result = []
        request = {'view_name': view_name}
        request.update(kwargs)
        resp = self._api_request('view.py', request)
        header = resp[0]
        for data in resp[1:]:
            item = {}
            for i in range(len(header)):
                item[header[i]] = data[i]
            result.append(item)
        return result
