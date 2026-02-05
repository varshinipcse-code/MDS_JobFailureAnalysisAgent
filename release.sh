# set -e
#!/bin/bash

# login before execute this script
# docker login dockerhub.paypalcorp.com
# Get the current date and time
timestamp=$(date +"%y%m%d_%H%M%S")

# Build the docker image
docker build -f Dockerfile -t dockerhub.paypalcorp.com/aiml_featurestore/mdsutilservice:$timestamp .

# Push the docker image to the repository， before push: docker login dockerhub.paypalcorp.com
docker push dockerhub.paypalcorp.com/aiml_featurestore/mdsutilservice:$timestamp