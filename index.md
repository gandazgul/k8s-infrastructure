# K8s Infrastructure Config

install-k8s/ - This is a collection of scripts to deploy Kubernetes on Fedora.
Tested on Fedora 45. `KUBERNETES_MINOR` in `install-k8s/configNode.sh` sets the
Kubernetes and CRI-O version.

The rest is a GitOps setup using [Flux CD](https://fluxcd.io/flux/get-started/)
to deploy all infra and the supported applications.

We handled storage with PersistenceVolumes mapped to mount points on the host
and pre-existing claims created that pods can use as volumes. There's a k8s cron
job included to make differential backups between the main mount point and the
backup one.

[Get started now](#getting-started){: .btn .btn-primary }
[View it on GitHub](https://github.com/gandazgul/k8s-infrastructure){: .btn }

---

## My Home Setup

A small business server running as control plane node and worker. I plan to add
at least one other node to learn to manage a "cluster" and to try to automate
node on-boarding. I've tested the manual node on-boarding with VMs, and it works
well. Look at this script
[https://github.com/gandazgul/k8s-infrastructure/blob/main/install-k8s/2-configK8SNode.sh]

## Getting started

By following these steps you will install a fully functioning kubernetes control
plane/worker where you can run all of your applications.

1. Install Fedora 45 or later. The SSH config needs it.
   1. During install set the hostname, this will be the name of this node, you
      can do this after install
   2. Create a user, kubectl doesn't like running as root for good reason
   3. Remove the swap, kubernetes is not compatible with swap at the moment and
      will complain about it.
   4. Put a login key of an allowed type (`ssh-mldsa44-ed25519`,
      `ecdsa-sha2-nistp384` or `ssh-ed25519`) in `~/.ssh/authorized_keys` of
      that user. Step 6 installs the Strict sshd config, which refuses RSA
      keys and password logins, and it stops if this file has no allowed key.
      See [SSH config for the Fedora host](install-k8s/ssh/README.md).
2. Check out this repo on another machine
3. Customize this file: `~/install-k8s/1-fedoraPostInstall.sh` - it will install
   some packages and setup the mount points as I like them
4. Copy the scripts over `scp -r ./install-k8s fedora-ip:~/`
5. `ssh fedora-ip`
6. Run your modified `~/install-k8s/1-fedoraPostInstall.sh`. It also installs
   the Strict sshd config with `install-k8s/ssh/apply-ssh-config.sh`. See
   [SSH config for the Fedora host](install-k8s/ssh/README.md).
7. Then run `~/install-k8s/2-configK8SControlPlane.sh` - This will install K8s
   and configure the server to run pods, it will also install Flannel network
   plugin
   - Wait for the flannel for your architecture to show `1` in all columns then
     press ctrl+c
8. If something fails, you can reset with `sudo kubeadm reset`, delete
   kubeadminit.lock and try again, all the scripts are safe to re-run.
9. Verify Kubelet that is running with `sudo systemctl status kubelet` Once
   Flannel is working, and you verified kubelet:
10. This step is optional if you want to enable running VMs with KVM and useing
    Cockpit as the UI
11. Verify kubectl works: (NOTE: Kubectl does not need sudo, it will fail with
    sudo)
    - `kubectl get nodes` ← gets all nodes, you should see your node listed and
      `Ready`
    - `kubectl get all --all-namespaces` ← shows everything that’s running in
      kubernetes

### Setting up your local machine for using k8s

On your local machine (NOTE: Only works on your local network):

1. Install kubectl (`brew install kubernetes-cli` or find the package for your
   linux distro that install kubectl, kubernetes-client in Fedora)
2. `scp fedora-ip:~/.kube/config ~/.kube/config` <-- configuration file for
   connecting to the cluster
3. Test with `kubectl get nodes` you should see your node listed, if not check
   the permissions on the config file (should be owned by your user/group).
4. Install Flux CLI with `brew install fluxcd/tap/flux`

### To install the applications

1. On the root of project create a directory under clusters/ and copy the
   ClusterKustomization.yaml from another cluster
2. Modify ClusterKustomization to change the name and the path, you can also
   here add variables to replace that are unique to your deployment under
   postBuild:
3. run
   `cp ./infrastructure/setup/secrets.env.example ./clusters/[YOUR NAME HERE]/secrets.env`
4. Fill in secrets with your passwords and other settings
5. make a directory in your cluster folder called apps and create a
   kustomization.yaml inside, look at the clusters in this repo
   1. Add in each app you'd like to deploy
   2. You can create other HelmRealeases, Kustomizations, or plain k8s files in
      this folder they will all be synced up to your k8s cluster
6. Install flux and configure your cluster by running
   `./infrastructure/setup/install-flux.sh [your folder name here]`
7. A SealedSecret.yaml file will be created in your folder, you can commit this
   file, your secrets.env should be ignored. The values haven been encrypted
   with a cert stored in your cluster.
8. Finally add the GitRepo with
   `kubectl apply -f ./infrastructure/setup/GitRepoSync.yaml`

### To delete all applications

1. Comment the file references from your apps/kustomization.yaml file and
   reconcile.

## Services Included:

All URLs are the service's url as a subdomain of the CLUSTER_DOMAIN_NAME secret
(See `secrets.example.sh`). e.g. dashboard.example.com. All of these are
defaults they can be customized per release by copying the original file and
changing the values to suit your needs.

Traefik serves HTTP and HTTPS on ports 80 and 443. The Gateway terminates
TLS on `websecure`, and app HTTPRoutes attach to that listener. On the
gandazgul LAN, open the [Traefik dashboard](https://ingress.dumbhome.uk/dashboard/).
The root path of that host is not routed. See the
[operations guide](docs/traefik-operations.md#s4-remove-the-standby-on-gandazgul)
for deployment and verification.

| Service Name                                                    | URL                                    | Port               | Docs                                                   |
| :-------------------------------------------------------------- | :------------------------------------- | :----------------- | ------------------------------------------------------ |
| Cert Manager                                                    | -                                      | -                  | [README](https://github.com/jetstack/cert-manager)     |
| Cronjobs (rdiff-backup)                                         | -                                      | -                  | [Docs](https://www.nongnu.org/rdiff-backup/docs.html)  |
| Traefik Gateway API edge                                        | ingress (LAN dashboard only)           | 80, 443            | [Operations guide](docs/traefik-operations.md)       |
| K8s Dashboard                                                   | dashboard                              | -                  | [README](https://github.com/kubernetes/dashboard)      |
| Plex                                                            | plex                                   | -                  | [README](https://github.com/munnerz/kube-plex)         |
| Torrents (Transmission, OpenVPN, Prowlarr,<br />Radarr, Sonarr) | transmission,<br />movies, tv, seedbox | -                  | -                                                      |
| Gogs                                                            | gogs                                   | -                  | [README](https://hub.helm.sh/charts/incubator/gogs)    |
| Resilio Sync                                                    | resilio                                | -                  | -                                                      |
| Samba                                                           | -                                      | 139, 445, 137, 138 | -                                                      |
| Prometheus                                                      | prometheus                             | -                  | [README](https://hub.helm.sh/charts/stable/prometheus) |
| AlertManager (Prometheus)                                       | alerts                                 | -                  | Same                                                   |
| Grafana                                                         | grafana                                | -                  | [README](https://hub.helm.sh/charts/stable/grafana)    |
| No-ip                                                           | -                                      | -                  | [README](https://hub.helm.sh/charts/stabl)             |

## Node maintenance

### How to reboot a node

1. Run this to stop all pods, delete-local-data doesnt actually delete anything,
   if any pods are using emptyDir as a volume it gets deleted, is just a
   warning.

   `kubectl drain [node-name] --ignore-daemonsets --delete-local-data`

2. Do any maintenance needed and reboot
3. Run this to allow pods to be started on this node again.

   `kubectl uncordon [node-name]`

### How to upgrade the kubernetes control plane and nodes

It's fairly easy and I've done it before successfully.

Upgrade one minor version at a time, for example 1.34 to 1.35, then 1.35 to
1.36. Kubernetes does not support skipping a minor version. The commands are for
DNF5 (Fedora 41 and later). DNF5 does not accept `--disableexcludes`.

1. Each Kubernetes and CRI-O repo has packages for one minor version only. In
   the repo files in `/etc/yum.repos.d/`, change the minor version in `baseurl`
   and `gpgkey` of the `kubernetes` and `cri-o` repos to the next minor
   version. Also change `KUBERNETES_MINOR` in `install-k8s/configNode.sh`.
2. `sudo dnf list --showduplicates kubeadm --setopt=disable_excludes=kubernetes`
   find the latest of the next version in the list it should look like
   1.XY.x-\*, where x is the latest patch
3. Install kubeadm, replace x in 1.XY.x-\* with the latest patch version
   `sudo dnf install -y kubeadm-'1.XY.x-*' --setopt=disable_excludes=kubernetes`
   1. Verify that the download works and has the expected version:
      `kubeadm version`
   2. Verify the upgrade plan: `kubeadm upgrade plan` This command checks that
      your cluster can be upgraded, and fetches the versions you can upgrade to.
      It also shows a table with the component config version states.
4. Choose a version to upgrade to, and run the appropriate command. For example:
   `sudo kubeadm upgrade apply v1.XY.x` Once the command finishes you should
   see:
   `[upgrade/successful] SUCCESS! Your cluster was upgraded to "v1.XY.x". Enjoy!`
5. Drain the node
   `kubectl drain k8s-master --ignore-daemonsets --delete-emptydir-data`
6. Upgrade kubelet, kubectl, cri-tools and CRI-O
   `sudo dnf install -y kubelet-'1.XY.x-*' kubectl-'1.XY.x-*' --setopt=disable_excludes=kubernetes`
   `sudo dnf upgrade -y cri-tools --setopt=disable_excludes=kubernetes`
   `sudo dnf upgrade -y cri-o`
   The cri-tools patch version is not the same as the Kubernetes patch version,
   so do not give a version. The repo has only the new minor version.
7. Restart CRI-O and the kubelet:
   1. `sudo systemctl daemon-reload`
   2. `sudo systemctl restart crio kubelet`
8. Uncordon the node `kubectl uncordon k8s-master`
9. Full instructions here
   https://kubernetes.io/docs/tasks/administer-cluster/kubeadm/kubeadm-upgrade/

## License

Unless specifically noted, all parts of this project are licensed under the
[MIT license](https://github.com/gandazgul/k8s-infrastructure/blob/main/LICENSE.md).

## Contributing

Contributions are more than welcome. Please open a PR with a good title and
description of the change you are making. Links to docs or examples are great.
