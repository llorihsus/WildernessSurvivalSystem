/*****************************************************************************************/
/* Sara Downing                                                                          */
/* Bronco ID: 017687423                                                                  */
/* CS 3310, Fall 2026                                                                    */
/* Programming Assignment 3                                                              */
/* Prog3 class: takes input file of canoe cost matrix and outputs optimal cost matrix,   */
/*              rental swaps, and the cotimal cost from 0 to n - 1                       */  
/*****************************************************************************************/

import java.io.File;
import java.util.ArrayList;
import java.util.Scanner;

public class Prog3 {
    public static void main(String[] args) throws Exception{
        Scanner input = new Scanner(System.in);     // creates Scanner object to read user input
        System.out.print("Please enter input file name: ");
        String filename = input.nextLine().trim();  // stores filname of input file
        
        int[][] inputCost = createCostMatrix(filename); // stores cost matrix from input file
        int n = inputCost.length;                       // stores size of matrix

        int[][] optimalCost = new int[n][n]; // stores matrix with the cheapest path from post i to post j
        int[][] canoeSwitch = new int[n][n]; // tracks post where canoes are switched
        
        findOptimalCost(inputCost, optimalCost, canoeSwitch, n);
        printMatrix(optimalCost, n);
        printRentals(inputCost, optimalCost, canoeSwitch, n);
    }

/**************************************************************/
/* Method: createCostMatrix                                   */
/* Purpose: creates cost matrix from the given input file     */
/* Parameters:                                                */
/* String filename: name of input file used                   */
/**************************************************************/
    static int[][] createCostMatrix(String filename) throws Exception{
        Scanner fileInput = new Scanner(new File(filename)); // creates Scanner object to read input file
        int n = fileInput.nextInt();                         // n = array size, n x n array
        int[][] inputCost = new int[n][n];                   // creates array to store input cost matrix

        for(int a = 0; a < n - 1; a++){
            for(int b = a + 1; b < n; b++){
                inputCost[a][b] = fileInput.nextInt();
            }
        }
        
        fileInput.close();
        return inputCost;
    }

/**************************************************************/
/* Method: findOptimalCost                                    */
/* Purpose: fills in optimal and swap arrays                  */
/* Parameters:                                                */
/* int[][] cost: input cost matrix                            */
/* int[][] optimal: matrix with optimal cost values           */
/* int[][] swap: matrix with post numbers where swaps happen  */
/* int n: size of the matrix                                  */
/**************************************************************/
    static void findOptimalCost(int[][] cost, int[][] optimal, int[][] swap, int n){
        // run algorithm on shortest trips first
        for(int difference = 1; difference < n; difference++){
            for(int i = 0; i + difference < n; i++){
                int j = i + difference;

                // no switches
                optimal[i][j] = cost[i][j]; 
                swap[i][j] = -1;

                // switch canoes at post #split
                for(int split = i + 1; split < j; split++){
                    int totalCost = optimal[i][split] + optimal[split][j];
                    if(totalCost < optimal[i][j]){
                        optimal[i][j] = totalCost;
                        swap[i][j] = split;
                    }
                }
            }
        }
    }

/**************************************************************/
/* Method: printMatrix                                        */
/* Purpose: prints the optimal cost matrix                    */
/* Parameters:                                                */
/* int[][] optimal: matrix with optimal cost values           */
/* int n: size of the matrix                                  */
/**************************************************************/
    static void printMatrix(int[][] optimal, int n){
        System.out.println("\nOptimal Cost Matrix: ");
        System.out.printf("     ");
        for(int j = 0; j < n; j++){
            System.out.printf("%5d", j);
        } 
        System.out.println();
        for(int i = 0; i < n; i++){
            System.out.printf("%5d", i);
            for(int j = 0; j < n; j++){
                if(j <= i){
                    System.out.printf("%5s", "-");
                } else{
                    System.out.printf("%5d", optimal[i][j]);
                }
            }
            System.out.println();
        }
    }

/**************************************************************/
/* Method: printRentals                                       */
/* Purpose: prints the rental sequence and final optimal cost */
/* Parameters:                                                */
/* int[][] cost: input cost matrix                            */
/* int[][] optimal: matrix with optimal cost values           */
/* int[][] swap: matrix with post numbers where swaps happen  */
/* int n: size of the matrix                                  */
/**************************************************************/
    static void printRentals(int[][] cost, int[][] optimal, int[][] swap, int n){
        ArrayList<int[]> rentalSequence = new ArrayList<>(); // stores rental canoe sequence
        rentals(0, n - 1, swap, rentalSequence);
        System.out.println();
        System.out.println("Rentals to use: ");
        for(int[] rental : rentalSequence){
            System.out.println(rental[0] + " -> " + rental[1]);
        }
        System.out.println("\nOptimal cost from 0 to " + (n - 1) + ": " + optimal[0][n - 1]);
    }

/**************************************************************/
/* Method: rentals                                            */
/* Purpose: uses swap array to create list of canoes used for */
/*          the optimal sequence                              */
/* Parameters:                                                */
/* int i: row index                                           */
/* int j: column index                                        */
/* int[][] swaps: matrix with post numbers where swaps happen */
/* ArrayList<int[]> output: small array, part of the rental   */
/*                          sequence                          */
/**************************************************************/
    static void rentals(int i, int j, int[][] swaps, ArrayList<int[]> output){
        if(swaps[i][j] == -1){
            output.add(new int[]{i, j});
        }else{
            rentals(i, swaps[i][j], swaps, output);
            rentals(swaps[i][j], j, swaps, output);
        }
    }
}
