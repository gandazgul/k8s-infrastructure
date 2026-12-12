#!/bin/bash

host_setup=
if [[ $# -gt 0 ]]; then
    if [[ $# -ne 1 || ! $1 =~ ^[a-zA-Z0-9_-]+$ || ! -d "../clusters/$1" ]]; then
        echo "Usage: $0 [cluster-config-directory-name]" >&2
        exit 64
    fi
    host_setup="../clusters/$1/prepare-host.sh"
fi

./configNode.sh || exit 1

# Set the hostname before any cluster-specific host setup.
if [[ ! -f "/etc/kubernetes/kubelet.conf" ]]; then
    sudo hostnamectl --static --transient hostname k8s-control-plane || exit 1
fi
if [[ -n "$host_setup" && -f "$host_setup" ]]; then
    "$host_setup" || exit 1
fi

printf "\nInstalling kubernetes ===================================================================================\n"
# Check if kubeadm already ran, do kubeadm reset to re-run
if [[ ! -f "/etc/kubernetes/kubelet.conf" ]]; then
    sudo systemctl enable kubelet.service
    sudo kubeadm config images pull
    sudo kubeadm init --config=./kubeadm.yaml || exit 1
else
    printf "\nNOTE: Looks like kubeadm init already ran. If you want to run it again, run kubeadm reset ===============\n"
fi;

printf "\nCopy kubectl config ======================================================================================\n"
mkdir -p $HOME/.kube
sudo cp -i /etc/kubernetes/admin.conf $HOME/.kube/config
sudo chown $(id -u):$(id -g) $HOME/.kube/config

printf "\nInstalling flannel =======================================================================================\n"
kubectl apply -f https://github.com/flannel-io/flannel/releases/latest/download/kube-flannel.yml

printf "\n\n=========================================================================================================\n"
printf "Kubernetes is now installed. Please check the status of flannel and kubelet to make sure the network is ready before we proceed to the next step."
printf "\nVerify that is running:\n"
kubectl get nodes
printf "\n"
kubectl get ds --watch --all-namespaces

echo -n "I have to restart in order to finish installing K8s. After reboot, run step 3. Reboot? (y/n)? "
read answer
if [ "$answer" != "${answer#[Yy]}" ] ;then
    sudo reboot
fi;
